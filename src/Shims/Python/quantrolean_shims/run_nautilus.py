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
"""Worker: run the nautilus_trader strategies of ONE file on the corpus bars and write a result JSON.

  python -I -B run_nautilus.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                               [--bars <folder>] [--max-classes 4] [--max-bars 20000] [--trades] [--equity]
                               [--modules <folder>] [--libs <folder>]

The file runs as __main__ under the sandbox (quantrolean_shims.sandbox) with an empty argv and stdin, so its classes
get defined; its own main usually stops early (a data catalog, a CSV or arguments it cannot have) - that is recorded
as main_error. A relative import of the file (from .config import X) looks in its repository module folder (--modules)
as the file's own package, else gets a placeholder module [RELATIVE-IMPORTS]. Then each leaf Strategy subclass it
defines runs in a BacktestEngine of its own ("own" mode):

- Instruments [FILE-INSTRUMENTS]: every instrument id the file writes out as a string ("EUR/USD.SIM",
  "BTCUSDT-PERP.BINANCE", "AAPL.XNAS") is built with exactly that id: an FX pair "AAA/BBB" (or six letters of two fiat
  codes) -> TestInstrumentProvider.default_fx_ccy, a crypto pair (a stablecoin quote or a known coin base) -> the
  btcusdt_binance / btcusdt_perp_binance template with the id and currencies replaced, anything else ->
  TestInstrumentProvider.equity(symbol, venue). Its prices come from the corpus symbol its name points to (index
  roots ES / SPY / NQ / QQQ ... -> US500 / NAS100, else bars.BarSource.symbol_of; a name without corpus bars gets the
  main symbol's and is listed as substituted). After them come the Instrument objects the file's module holds once it
  ran (USDJPY_SIM = TestInstrumentProvider.default_fx_ccy("USD/JPY")), as they are, with their corpus symbol found
  the same way. The first of them is the main instrument; a file that names none gets
  one from its words (runner_common.symbols_for, default US500): EURUSD / GBPUSD / XAUUSD -> default_fx_ccy (venue
  SIM), BTCUSD / ETHUSD -> btcusdt_binance / ethusdt_binance, US500 / NAS100 -> equity(<symbol>, "SIM"). Each venue:
  NETTING, MARGIN account, 10000 of USDT when all its instruments are quoted in a stablecoin, else of USD (the
  account's base currency), no bar execution (the ticks below drive the matching).
- Config: the class the strategy's __init__ annotates (an __init__ inherited from the platform's Strategy takes an
  unannotated config on either engine [INHERITED-INIT]), else <Strategy>Config, else the file's StrategyConfig subclass
  whose fields cover most of the config.<name> reads of the strategy, else StrategyConfig [CONFIG-BY-USE]. Every
  field keeps its default, except: a field named *instrument_id* keeps a default that is one of the run's
  instruments, else gets the main instrument (a list field a one-item list); a field named *bar_type* keeps a default
  on one of the run's instruments, else gets its specification on the main instrument; a bar_type field without a
  default gets the first bar specification the file writes out [TEXT-BAR-TYPE]; any other field the constant value
  the file's own first call of the config class gives it (Cfg(fast=10, trade_size=Decimal("1"))) [FILE-CONFIG]. A
  further parameter of the strategy's __init__ gets the constant the file's own call of the strategy class gives it,
  an instrument / bar type as above, else its default. A required field or parameter the runner cannot fill that way
  ends the run with status "config_required" (the names listed).
- Data [NAUT-DATA]: a dry run on the first 3 bars records what the strategy subscribes to in on_start
  (subscribe_bars / subscribe_quote_ticks / subscribe_trade_ticks, recorded on the strategy's own class). The tick
  time frame is the smallest time-bar step it subscribes to that the corpus can build (seconds and non-time
  aggregations: 1 minute), else the time frame the file's words name (standins.timeframe_for). For the main
  instrument and every run instrument it subscribes to, every corpus bar of that time frame (the last --max-bars)
  becomes four QuoteTicks, bid = ask (the corpus has no spread), size 1000000: open, then the extreme nearer to the
  open (low for a bar that closes at or above its open, else high), the other extreme, close - at 400 / 300 / 200 /
  100 ms before the bar's close time; TradeTicks at the same prices (volume / 4, aggressor by the price move) when the
  strategy subscribes to trade ticks or to an INTERNAL LAST bar type of it; and the bars themselves for every
  EXTERNAL time bar type it subscribes to, built from the corpus at that type's step, stamped at their close.
  Subscriptions on other instruments are listed (foreign_subscriptions): they get no data.

Trades and equity [NAUT-FILLS] come from the order fills (OrderFilled events), the same way for every engine: per
strategy and instrument a signed position; a trade opens when it leaves 0 and closes when it returns to 0 (a fill
through 0 closes and opens). Row: open, close, instrument, average entry price, net pnl (quote currency, commissions
of the trade's fills deducted), bars, direction, largest size, average exit price, commission, units in. Equity per
main tick-bar close = start + realized - commissions + the open positions marked at their instrument's last close;
instruments quoted in another currency than the account's stay out of it (equity_excludes). The accounts' own
balances at the end are reported beside it (account_end) as a check.

Modules the file imports that this environment lacks become placeholders (runner_common), as in the other runners.

Differential test: with QL_NAUT_REFERENCE set to the site folder of an original nautilus_trader install, that
package is imported (the result names the engine "reference"); without it QuantroLean's own package (not written
yet, see the README)."""
from __future__ import annotations

import argparse
import ast
import builtins
import importlib.util
import inspect
import io
import json
import os
import re
import sys
import time
import traceback
import types
from collections import Counter
from decimal import Decimal
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_NAUT_REFERENCE") or ""
REAL_NAMES = str(Path(__file__).resolve().parent / "real_names" / "nautilus_trader.json")   # [REAL-NAMES]
if REFERENCE:
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.currencies import USD, USDT  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import (AccountType, AggregationSource, AggressorSide, OmsType,  # noqa: E402
                                         OrderSide)
from nautilus_trader.model.identifiers import InstrumentId, TradeId, Venue  # noqa: E402
from nautilus_trader.model.instruments import Instrument  # noqa: E402
from nautilus_trader.model.objects import Money  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.runner_common import (seed_draws, add_libs, add_repo_modules, flush_equity,  # noqa: E402
                                             install_missing_finder, load_real_names, preload, repo_modules,
                                             repo_sources, source_spec, symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, timeframe_for, yfinance_module  # noqa: E402

OWN_PACKAGES = ("nautilus_trader", "quantrolean_shims", "yfinance", "ccxt")
START_BALANCE = 10_000
TICK_SIZE = 1_000_000
DRY_BARS = 3
MAX_INSTRUMENTS = 8
NS = 1_000_000_000
# nautilus BarAggregation names of time bars -> seconds per step unit
AGG_S = {"SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400, "WEEK": 604800}
CORPUS_TF = {60: "1m", 300: "5m", 900: "15m", 1800: "30m", 3600: "1h", 14400: "4h", 86400: "1d"}
SPEC_RX = re.compile(r"(\{[^{}]*\}|\b\d+)?-(SECOND|MINUTE|HOUR|DAY|WEEK)-(BID|ASK|MID|LAST)(?:-(INTERNAL|EXTERNAL))?\b")
# the steps nautilus accepts for time bars: they divide the next unit (BarType.from_str rejects 7-MINUTE, 90-SECOND,
# 24-HOUR, 240-MINUTE with "invalid token")
VALID_STEPS = {"SECOND": (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30), "MINUTE": (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30),
               "HOUR": (1, 2, 3, 4, 6, 8, 12), "DAY": (1,), "WEEK": (1,)}
INST_RX = re.compile(r"""["']([A-Z0-9][A-Z0-9/_\-]{0,30}\.[A-Z][A-Z0-9_]{1,15})["']""")
NOT_VENUES = {"PY", "CSV", "JSON", "TXT", "MD", "LOG", "HTML", "PNG", "PARQUET", "YAML", "YML", "TOML", "PKL",
              "ZIP", "GZ", "DB", "INI", "CFG", "XLSX", "PDF", "SVG", "JPG", "FEATHER", "H5"}
STABLES = {"USDT", "USDC", "BUSD", "FDUSD", "TUSD", "DAI"}
COINS = {"BTC", "XBT", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "LTC", "DOT", "AVAX", "LINK", "MATIC", "TRX", "BCH",
         "SHIB", "ATOM", "UNI", "ETC", "XLM", "NEAR", "APT", "ARB", "OP", "SUI", "PEPE", "TON", "FIL", "AAVE"}
FIAT = {"USD", "EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "SEK", "NOK", "DKK", "SGD", "HKD", "CNH", "MXN",
        "ZAR", "TRY", "PLN", "HUF", "CZK", "XAU", "XAG"}
INDEX_ROOTS = {"US500": {"ES", "MES", "SPY", "SPX", "SPXUSD", "US500", "SP500", "VOO", "IVV", "SPXM"},
               "NAS100": {"NQ", "MNQ", "QQQ", "NDX", "NAS100", "US100", "USTEC", "TQQQ"}}
FUT_RX = re.compile(r"^([A-Z]{1,3})[FGHJKMNQUVXZ]\d{1,2}$")
CONFIG_NAMES = ("config", "_config", "cfg", "_cfg", "conf", "strategy_config", "params", "_params")
_NOT_CONSTANT = object()


class _Bars(BarSource):
    pass


def where(path: str) -> str:
    p = path.replace("\\", "/")
    if p == ARGS.file.replace("\\", "/"):
        return "strategy"
    if "/nautilus_trader/" in p:
        return "reference" if REFERENCE else "shim"
    if "/quantrolean_shims/" in p:
        return "runner"
    return "library"


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    own = next((f for f in reversed(tb) if f.filename.replace("\\", "/") == ARGS.file.replace("\\", "/")), None)
    return {"type": type(e).__name__, "msg": str(e)[:600],
            "where": where(inner.filename) if inner else "", "line": f"{Path(inner.filename).name}:{inner.lineno}"
            if inner else "", "file_line": own.lineno if own else None}


# ---------------------------------------------------------------- instruments [FILE-INSTRUMENTS]

def _with_id(inst, iid: str, base: str | None = None, quote: str | None = None):
    """a copy of a template instrument with another id (and base / quote currency)"""
    d = type(inst).to_dict(inst)
    d["id"] = iid
    d["raw_symbol"] = iid.rsplit(".", 1)[0]
    if base and "base_currency" in d:
        d["base_currency"] = base
    if quote:
        for k in ("quote_currency", "settlement_currency"):
            if k in d:
                d[k] = quote
    return type(inst).from_dict(d)


def build_instrument(iid: str):
    """the instrument for an id the file writes out (see the module docstring)"""
    sym, venue = iid.rsplit(".", 1)
    root = sym.split("-")[0].upper()
    perp = "PERP" in sym.upper() or "SWAP" in sym.upper()
    if "/" in root:
        base, quote = root.split("/")[:2]
    else:
        quote = next((q for q in sorted(STABLES | FIAT | {"BTC", "ETH"}, key=len, reverse=True)
                      if root.endswith(q) and len(root) > len(q)), "")
        base = root[:-len(quote)] if quote else root
    if quote and (quote in STABLES or base in COINS):
        tmpl = TestInstrumentProvider.btcusdt_perp_binance() if perp else TestInstrumentProvider.btcusdt_binance()
        return _with_id(tmpl, iid, base, quote)
    if quote and base in FIAT and quote in FIAT:
        fx = TestInstrumentProvider.default_fx_ccy(f"{base}/{quote}", Venue(venue))
        return fx if str(fx.id) == iid else _with_id(fx, iid)
    return TestInstrumentProvider.equity(sym, venue)


def instrument_for(symbol: str):
    """the main instrument of a file that names none, from its corpus symbol"""
    if symbol in ("EURUSD", "GBPUSD", "XAUUSD"):
        return TestInstrumentProvider.default_fx_ccy(symbol[:3] + "/" + symbol[3:])
    if symbol == "BTCUSD":
        return TestInstrumentProvider.btcusdt_binance()
    if symbol == "ETHUSD":
        return TestInstrumentProvider.ethusdt_binance()
    return TestInstrumentProvider.equity(symbol, "SIM")


def corpus_symbol(iid: str, bars: _Bars) -> str:
    sym = iid.rsplit(".", 1)[0].split("-")[0]
    root = sym.replace("/", "").upper()
    m = FUT_RX.match(root)
    for name, roots in INDEX_ROOTS.items():
        if root in roots or (m and m.group(1) in roots):
            return name
    return bars.symbol_of(sym)


class Universe:
    """the run's instruments: id text -> (instrument, corpus symbol); main = the first: the ids the file writes out,
    then the Instrument objects its module holds (TestInstrumentProvider.default_fx_ccy("USD/JPY") ...)"""

    def __init__(self, text: str, bars: _Bars, main_symbol: str, env: dict):
        self.items, self.unbuilt = {}, {}
        for inst in [v for v in env.values() if isinstance(v, Instrument)]:
            if str(inst.id) not in self.items and len(self.items) < MAX_INSTRUMENTS:
                self.items[str(inst.id)] = (inst, corpus_symbol(str(inst.id), bars))
        module_items, self.items = self.items, {}
        for iid in dict.fromkeys(m.group(1) for m in INST_RX.finditer(text)):
            if iid.rsplit(".", 1)[1] in NOT_VENUES or len(self.items) >= MAX_INSTRUMENTS:
                continue
            try:
                InstrumentId.from_str(iid)
                inst = build_instrument(iid)
            except Exception as e:  # noqa: BLE001 - an id the engine cannot take is listed, not guessed
                self.unbuilt[iid] = f"{type(e).__name__}: {str(e)[:120]}"
                continue
            self.items[str(inst.id)] = (inst, corpus_symbol(iid, bars))
        for iid, item in module_items.items():
            if iid not in self.items and len(self.items) < MAX_INSTRUMENTS:
                self.items[iid] = item
        if not self.items:
            inst = instrument_for(main_symbol)
            self.items[str(inst.id)] = (inst, main_symbol)
        self.main_id = next(iter(self.items))
        self.main = self.items[self.main_id][0]

    def has(self, iid) -> bool:
        return str(iid) in self.items

    def venues(self) -> dict:
        out = {}
        for inst, _ in self.items.values():
            out.setdefault(str(inst.id.venue), []).append(inst)
        return out


def account_currency(insts) -> object:
    return USDT if all(str(i.quote_currency) in STABLES for i in insts) else USD


# ---------------------------------------------------------------- config and strategy construction

def spec_of(bar_type) -> tuple:
    """(step, aggregation name, price type name) of a bar type, read from its text (spec.aggregation is a number)"""
    step, agg, price = str(bar_type.spec).split("-")[:3]
    return int(step), agg, price


def ns_of(dates: pd.Series) -> np.ndarray:
    """nanoseconds since the epoch of a UTC datetime column, whatever unit the column has (pandas 3: us)"""
    return dates.dt.tz_localize(None).astype("datetime64[ns]").to_numpy().astype("int64")


def _swap_bar_type(value, inst_id):
    """a bar type (object or string) with another instrument, its specification (the last 3 or 4 parts: step,
    aggregation, price type, source) kept; a composite bar type (A@B) keeps only its own part"""
    parts = str(value).split("@")[0].split("-")
    spec = "-".join(parts[-4:] if parts[-1] in ("INTERNAL", "EXTERNAL") else parts[-3:] + ["EXTERNAL"])
    new = f"{inst_id}-{spec}"
    return new if isinstance(value, str) else BarType.from_str(new)


def bar_type_from_text(text: str, inst_id) -> BarType:
    """[TEXT-BAR-TYPE] a bar type for a bar_type field without a default: the first bar specification the file
    writes out (1-MINUTE-BID-INTERNAL, {tf}-MINUTE-LAST-EXTERNAL ...); a step that is a placeholder becomes the
    largest step nautilus accepts in that unit that is not longer than the file's time frame (standins.timeframe_for),
    at least 1; no specification at all: the file's time frame as LAST-EXTERNAL bars"""
    tf_s = next((s for s, name in CORPUS_TF.items() if name == timeframe_for(text)), 86400)
    m = SPEC_RX.search(text)
    if not m:
        unit = "DAY" if tf_s % 86400 == 0 else "HOUR" if tf_s % 3600 == 0 else "MINUTE"
        return BarType.from_str(f"{inst_id}-{tf_s // AGG_S[unit]}-{unit}-LAST-EXTERNAL")
    step, unit, price, source = m.groups()
    if not (step or "").isdigit():
        step = str(max((s for s in VALID_STEPS[unit] if s * AGG_S[unit] <= tf_s), default=1))
    return BarType.from_str(f"{inst_id}-{step}-{unit}-{price}-{source or 'EXTERNAL'}")


PURE_CALLS = {"Decimal", "int", "float", "str", "bool", "round", "abs", "min", "max", "secs_to_nanos",
              "millis_to_nanos", "micros_to_nanos", "timedelta", "Timedelta"}
PURE_METHODS = {("Quantity", "from_str"), ("Quantity", "from_int"), ("Price", "from_str"), ("Price", "from_int"),
                ("InstrumentId", "from_str"), ("BarType", "from_str"), ("pd", "Timedelta"), ("datetime", "timedelta"),
                ("decimal", "Decimal")}
PLAIN = (int, float, str, bool, Decimal, type(None))
BINOPS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
          ast.Div: lambda a, b: a / b, ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b,
          ast.Pow: lambda a, b: a ** b if abs(b) <= 64 else _refuse()}


def _refuse():
    raise ValueError("not a constant")


def _value(node, env: dict):
    """[FILE-CONFIG] the value of a constant expression of the file: constants, + - * / // % ** of them, lists /
    tuples / dicts of them, the file's module-level names that hold plain values (numbers, strings, Decimal), and
    calls of pure functions (PURE_CALLS / PURE_METHODS) on such values; raises ValueError for anything else"""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        v = env.get(node.id, _NOT_CONSTANT)
        if isinstance(v, PLAIN) or isinstance(v, (list, tuple)) and all(isinstance(x, PLAIN) for x in v):
            return v
        _refuse()
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _value(node.operand, env)
        return -v if isinstance(node.op, ast.USub) else +v
    if isinstance(node, ast.BinOp) and type(node.op) in BINOPS:
        a, b = _value(node.left, env), _value(node.right, env)
        try:
            v = BINOPS[type(node.op)](a, b)
        except Exception as e:  # noqa: BLE001 - an operation that fails is no constant
            raise ValueError("not a constant") from e
        if isinstance(v, (str, list, tuple)) and len(v) > 10_000:
            _refuse()
        return v
    if isinstance(node, (ast.List, ast.Tuple)):
        items = [_value(e, env) for e in node.elts]
        return items if isinstance(node, ast.List) else tuple(items)
    if isinstance(node, ast.Dict) and None not in node.keys:
        return {_value(k, env): _value(v, env) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Name) and f.id in PURE_CALLS:
            fn = Decimal if f.id == "Decimal" else getattr(builtins, f.id, None) or env.get(f.id)
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, f.attr) in PURE_METHODS:
            owner = env.get(f.value.id)
            fn = getattr(owner, f.attr, None) if owner is not None else None
        else:
            fn = None
        if not callable(fn):
            _refuse()
        args = [_value(a, env) for a in node.args]
        kwargs = {k.arg: _value(k.value, env) for k in node.keywords if k.arg}
        try:
            return fn(*args, **kwargs)
        except Exception as e:  # noqa: BLE001 - a call that fails is no constant
            raise ValueError("not a constant") from e
    _refuse()


def call_literals(tree, name: str, env: dict) -> tuple:
    """[FILE-CONFIG] (positional values, keyword values) of the calls of `name` in the file, in source order: per
    keyword and per position the first call that gives it a constant; a position without one is _NOT_CONSTANT"""
    calls = [n for n in (ast.walk(tree) if tree is not None else ()) if isinstance(n, ast.Call) and
             (n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute)
              else None) == name]
    pos, kw = [], {}
    for node in sorted(calls, key=lambda n: (n.lineno, n.col_offset)):
        for i, a in enumerate(node.args):
            if i < len(pos) and pos[i] is not _NOT_CONSTANT:
                continue
            try:
                v = _value(a, env)
            except (ValueError, RecursionError):
                v = _NOT_CONSTANT
            if i < len(pos):
                pos[i] = v
            else:
                pos.append(v)
        for k in node.keywords:
            if k.arg is None or k.arg in kw:
                continue
            try:
                kw[k.arg] = _value(k.value, env)
            except (ValueError, RecursionError):
                continue
    return pos, kw


REQUIRED = object()   # a config field without a default (struct_fields), its own marker


def struct_fields(cfg_cls):
    """(name, annotation text, default or REQUIRED) of a config's fields, without resolving the annotations (a file
    may annotate with names it never imports)"""
    names, defaults = cfg_cls.__struct_fields__, cfg_cls.__struct_defaults__
    ann = {}
    for k in reversed(cfg_cls.__mro__):
        ann.update(vars(k).get("__annotations__", {}))
    first_default = len(names) - len(defaults)
    for i, name in enumerate(names):
        d = defaults[i - first_default] if i >= first_default else REQUIRED
        if type(d).__name__ == "NoDefaultType":   # a required field of a kw_only config, between fields with defaults
            d = REQUIRED
        if type(d).__name__ == "Factory":
            d = d.factory()
        a = ann.get(name, "")
        yield name, a if isinstance(a, str) else getattr(a, "__name__", "") + " " + str(a), d


def class_node(tree, name: str):
    for node in ast.walk(tree) if tree is not None else ():
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    return None


def config_reads(tree, cls) -> set:
    """the X of every config.X / self.config.X read in the strategy class's source"""
    node = class_node(tree, cls.__name__)
    out = set()
    for n in ast.walk(node) if node is not None else ():
        if not isinstance(n, ast.Attribute):
            continue
        v = n.value
        if isinstance(v, ast.Name) and v.id in CONFIG_NAMES or isinstance(v, ast.Attribute) and \
                isinstance(v.value, ast.Name) and v.value.id == "self" and v.attr in CONFIG_NAMES:
            out.add(n.attr)
    return out


def init_params(cls) -> list:
    """the parameters of a strategy class's __init__ after self (no *args, **kwargs). [INHERITED-INIT] the platform's
    own Strategy.__init__, inherited unchanged, is (config=None) on either engine: the original's compiled one shows
    only (self, /, *args, **kwargs) to inspect.signature, yet takes the config like the shim's"""
    if cls.__init__ is Strategy.__init__:
        return [inspect.Parameter("config", inspect.Parameter.POSITIONAL_OR_KEYWORD, default=None)]
    return [p for p in inspect.signature(cls.__init__).parameters.values()
            if p.name != "self" and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)]


def config_class(cls, mod, tree):
    """[CONFIG-BY-USE] the config class of a strategy class (see the module docstring), or None for a strategy whose
    __init__ has no parameter that takes a config"""
    params = init_params(cls)
    if not params:
        return None
    ann = params[0].annotation
    if isinstance(ann, str):
        ann = vars(mod).get(ann.split("|")[0].strip().strip("'\""), ann)
    if inspect.isclass(ann) and issubclass(ann, StrategyConfig):
        return ann
    if ann is not inspect.Parameter.empty and params[0].name not in CONFIG_NAMES:
        return None   # the first parameter is something else (an instrument id ...)
    named = vars(mod).get(cls.__name__ + "Config")
    if inspect.isclass(named) and issubclass(named, StrategyConfig):
        return named
    own = [c for c in vars(mod).values() if inspect.isclass(c) and issubclass(c, StrategyConfig)
           and c is not StrategyConfig and c.__module__ == mod.__name__]
    reads = config_reads(tree, cls)
    scored = sorted(((len(reads & set(c.__struct_fields__)), i, c) for i, c in enumerate(own)),
                    key=lambda x: (-x[0], x[1]))
    if scored and (scored[0][0] > 0 or len(own) == 1):
        return scored[0][2]
    return StrategyConfig


def is_instrument_field(low: str, ftype_low: str) -> bool:
    """a config field or parameter that names an instrument: by name (*instrument_id*, instruments, instrument_ids)
    or annotation (InstrumentId)"""
    return "instrument_id" in low or low in ("instruments", "instrument_ids") or \
        "instrumentid" in ftype_low.replace("_", "")


def is_bar_type_field(low: str, ftype_low: str) -> bool:
    """a config field or parameter that names a bar type: by name (*bar_type* / *bartype*) or annotation (BarType)"""
    return "bar_type" in low or "bartype" in low or "bartype" in ftype_low.replace("_", "")


def instrument_value(default, ftype_low: str, many: bool, uni: Universe):
    first = (default or [None])[0] if many else default
    if first is not None and uni.has(first):
        return default
    text_type = isinstance(first, str) or first is None and "str" in ftype_low and "instrumentid" not in ftype_low
    one = uni.main_id if text_type else uni.main.id
    return [one] if many else one


def bar_type_value(default, has_default: bool, ftype_low: str, many: bool, uni: Universe, text: str):
    if not has_default:
        bt = bar_type_from_text(text, uni.main.id)
        one = str(bt) if "str" in ftype_low and "bartype" not in ftype_low else bt
        return [one] if many else one
    if default is None or (many and not default):
        return default
    swap = (lambda v: v if uni.has(str(v).split("@")[0].rsplit("-", 4)[0]) else _swap_bar_type(v, uni.main.id))
    return [swap(v) for v in default] if many else swap(default)


def make_config(cfg_cls, uni: Universe, text: str, tree, env: dict):
    """(config, missing required fields, fields taken from the file)"""
    kwargs, missing, taken = {}, [], []
    _, from_file = call_literals(tree, cfg_cls.__name__, env)
    for name, ftype, d in struct_fields(cfg_cls):
        low, ftype_low = name.lower(), ftype.lower()
        has_default = d is not REQUIRED
        default = d if has_default else None
        many = isinstance(default, (list, tuple)) or "list" in ftype_low or "sequence" in ftype_low or \
            low in ("instruments", "instrument_ids")
        if is_instrument_field(low, ftype_low):
            kwargs[name] = instrument_value(default, ftype_low, many, uni)
        elif is_bar_type_field(low, ftype_low):
            v = bar_type_value(default, has_default, ftype_low, many, uni, text)
            if v is not None or not has_default:
                kwargs[name] = v
        elif name in from_file:
            kwargs[name] = from_file[name]
            taken.append(name)
        elif not has_default:
            missing.append(name)
    if missing:
        return None, missing, []
    return cfg_cls(**kwargs), None, taken


def new_strategy(cls, mod, uni: Universe, text: str, tree):
    """(strategy, missing, filled from the file)"""
    params = init_params(cls)
    cfg_cls = config_class(cls, mod, tree)
    env = vars(mod)
    pos, kw = call_literals(tree, cls.__name__, env)
    args, kwargs, missing, used = [], {}, [], []
    for i, p in enumerate(params):
        low = p.name.lower()
        ann_low = str(p.annotation).lower()
        if i == 0 and cfg_cls is not None:
            cfg, miss, used = make_config(cfg_cls, uni, text, tree, env)
            if miss:
                return None, miss, []
            args.append(cfg)
            continue
        if is_instrument_field(low, ann_low) or low in ("instrument", "iid", "symbol_id"):
            v = instrument_value(None, ann_low, False, uni)
        elif is_bar_type_field(low, ann_low):
            v = bar_type_value(None, False, ann_low, False, uni, text)
        elif p.name in kw:
            v = kw[p.name]
            used.append(p.name)
        elif i < len(pos) and pos[i] is not _NOT_CONSTANT:
            v = pos[i]
            used.append(p.name)
        elif p.default is not p.empty:
            continue
        else:
            missing.append(p.name)
            continue
        if p.kind == p.POSITIONAL_ONLY:
            args.append(v)
        else:
            kwargs[p.name] = v
    if missing:
        return None, missing, []
    return cls(*args, **kwargs), None, used


def leaf_strategies(mod) -> list:
    classes = [c for c in vars(mod).values() if inspect.isclass(c) and issubclass(c, Strategy) and c is not Strategy
               and c.__module__ == mod.__name__]
    leaves = [c for c in classes if not any(o is not c and issubclass(o, c) for o in classes)]
    return leaves[:ARGS.max_classes]


# ---------------------------------------------------------------- data [NAUT-DATA]

class Subscriptions:
    """what a strategy class subscribes to, recorded on the class itself (a Python subclass of the engine's
    Strategy, so the wrappers are found before the engine's methods)"""

    def __init__(self, cls):
        self.bar_types, self.quotes, self.trades = [], set(), set()
        rec = self

        def sub_bars(this, bar_type, *a, **k):
            rec.bar_types.append(bar_type)
            return Strategy.subscribe_bars(this, bar_type, *a, **k)

        def sub_quotes(this, instrument_id, *a, **k):
            rec.quotes.add(str(instrument_id))
            return Strategy.subscribe_quote_ticks(this, instrument_id, *a, **k)

        def sub_trades(this, instrument_id, *a, **k):
            rec.trades.add(str(instrument_id))
            return Strategy.subscribe_trade_ticks(this, instrument_id, *a, **k)

        self.cls = cls
        self.saved = {n: cls.__dict__.get(n) for n in ("subscribe_bars", "subscribe_quote_ticks",
                                                         "subscribe_trade_ticks")}
        cls.subscribe_bars, cls.subscribe_quote_ticks, cls.subscribe_trade_ticks = sub_bars, sub_quotes, sub_trades

    def instruments(self) -> set:
        return {str(b.instrument_id) for b in self.bar_types} | self.quotes | self.trades

    def restore(self):
        for n, v in self.saved.items():
            if v is None:
                delattr(self.cls, n)
            else:
                setattr(self.cls, n, v)


def bar_seconds(bar_type) -> int | None:
    """seconds per bar of a time bar type, None for other aggregations (tick, volume, value ...)"""
    step, agg, _ = spec_of(bar_type)
    return step * AGG_S[agg] if agg in AGG_S else None


def tick_frame(subs: Subscriptions, uni: Universe, text: str) -> str:
    mine = [b for b in subs.bar_types if uni.has(b.instrument_id)]
    steps = [bar_seconds(b) for b in mine]
    usable = [s for s in steps if s in CORPUS_TF]
    if steps and (not usable or any(s is None or s < 60 for s in steps)):
        usable.append(60)
    if usable:
        return CORPUS_TF[min(usable)]
    tf = timeframe_for(text)
    return tf if tf in CORPUS_TF.values() else "1d"


def tf_seconds_of(tf: str) -> int:
    return next(s for s, name in CORPUS_TF.items() if name == tf)


def market_data(inst, frame: pd.DataFrame, tf_s: int, subs: Subscriptions | None, bars: _Bars, symbol: str) -> tuple:
    """(quotes, trades, external bars, tick-bar close stamps, tick-bar closes) of one instrument [NAUT-DATA]"""
    iid = inst.id
    close_ns = ns_of(frame["date"]) + tf_s * NS
    o, h, lo, c, v = (frame[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))
    want_trades = bool(subs and (str(iid) in subs.trades or any(
        b.aggregation_source == AggregationSource.INTERNAL and spec_of(b)[2] == "LAST"
        for b in subs.bar_types if str(b.instrument_id) == str(iid))))
    size = inst.make_qty(TICK_SIZE)
    quotes, trades, prev, n_trade = [], [], None, 0
    for i in range(len(frame)):
        seq = (o[i], lo[i], h[i], c[i]) if c[i] >= o[i] else (o[i], h[i], lo[i], c[i])
        for k, px in enumerate(seq):
            ts = int(close_ns[i] - (4 - k) * 100_000_000)
            p = inst.make_price(px)
            quotes.append(QuoteTick(instrument_id=iid, bid_price=p, ask_price=p, bid_size=size, ask_size=size,
                                    ts_event=ts, ts_init=ts))
            if want_trades:
                n_trade += 1
                side = AggressorSide.SELLER if prev is not None and px < prev else AggressorSide.BUYER
                trades.append(TradeTick(instrument_id=iid, price=p, size=inst.make_qty(max(v[i] / 4, 1.0)),
                                        aggressor_side=side, trade_id=TradeId(f"{iid.symbol}-{n_trade}"),
                                        ts_event=ts, ts_init=ts))
            prev = px
    ext = []
    for bt in (subs.bar_types if subs else []):
        if bt.aggregation_source != AggregationSource.EXTERNAL or str(bt.instrument_id) != str(iid):
            continue
        s = bar_seconds(bt)
        if not s or s % 60:   # tick / volume bars and seconds bars: the corpus has none
            continue
        f = bars.frame(symbol, CORPUS_TF.get(s) or (f"{s // 3600}h" if s % 3600 == 0 else f"{s // 60}m"))
        t_open = ns_of(f["date"])
        keep = t_open >= ns_of(frame["date"])[0]
        f, t_close = f[keep], t_open[keep] + s * NS
        for j, row in enumerate(f.itertuples(index=False)):
            ts = int(t_close[j])
            ext.append(Bar(bar_type=bt, open=inst.make_price(row.open), high=inst.make_price(row.high),
                           low=inst.make_price(row.low), close=inst.make_price(row.close),
                           volume=inst.make_qty(max(row.volume, 1.0)), ts_event=ts, ts_init=ts))
    return quotes, trades, ext, close_ns, c


def new_engine(uni: Universe):
    engine = BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    for venue, insts in uni.venues().items():
        cur = account_currency(insts)
        engine.add_venue(venue=Venue(venue), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                         starting_balances=[Money(START_BALANCE, cur)], base_currency=cur, bar_execution=False)
    for inst, _ in uni.items.values():
        engine.add_instrument(inst)
    return engine


# ---------------------------------------------------------------- trades and equity [NAUT-FILLS]

def fills_of(engine) -> list:
    """every OrderFilled of the run: (ts, strategy, instrument, signed qty, price, commission)"""
    out = []
    for order in engine.cache.orders():
        for ev in order.events:
            if type(ev).__name__ != "OrderFilled":
                continue
            q = float(ev.last_qty) * (1 if ev.order_side == OrderSide.BUY else -1)
            out.append((int(ev.ts_event), str(ev.strategy_id), str(ev.instrument_id), q, float(ev.last_px),
                        float(ev.commission.as_double()) if ev.commission is not None else 0.0))
    out.sort(key=lambda x: x[0])
    return out


def trades_from_fills(fills: list, mults: dict) -> tuple:
    """(closed trades, open position state per (strategy, instrument)) from the fills"""
    pos, closed = {}, []
    for ts, sid, iid, q, px, comm in fills:
        st = pos.setdefault((sid, iid), None)
        rest, comm_left = q, comm
        while rest:
            if st is None:
                st = {"open": ts, "qty": 0.0, "units": 0.0, "value_in": 0.0, "out": 0.0, "value_out": 0.0,
                      "largest": 0.0, "comm": 0.0, "dir": 1 if rest > 0 else -1}
            qty = st["qty"]
            if qty == 0 or (qty > 0) == (rest > 0):          # adds
                st["qty"] = qty + rest
                st["units"] += abs(rest)
                st["value_in"] += abs(rest) * px
                st["largest"] = max(st["largest"], abs(st["qty"]))
                st["comm"] += comm_left
                rest = 0.0
            else:                                            # reduces, maybe through 0
                part = min(abs(rest), abs(qty))
                share = part / abs(rest)
                st["comm"] += comm_left * share
                comm_left -= comm_left * share
                st["out"] += part
                st["value_out"] += part * px
                st["qty"] = qty + (part if qty < 0 else -part)
                rest += part if rest < 0 else -part
                if abs(st["qty"]) < 1e-12:
                    entry, exit_ = st["value_in"] / st["units"], st["value_out"] / st["out"]
                    gross = (exit_ - entry) * st["out"] * st["dir"] * mults.get(iid, 1.0)
                    closed.append({"open": st["open"], "close": ts, "instrument": iid, "entry": entry,
                                   "net": gross - st["comm"], "dir": st["dir"], "largest": st["largest"],
                                   "exit": exit_, "comm": st["comm"], "units": st["units"], "strategy": sid})
                    st = None
        pos[(sid, iid)] = st
    return closed, pos


def equity_curve(fills: list, steps_ns, marks: dict, mults: dict) -> np.ndarray:
    """start + realized - commissions + the open positions marked at their instrument's last close, per step; marks:
    instrument -> (close stamps, closes); fills of instruments without marks stay out"""
    eq = np.empty(len(steps_ns))
    idx = {iid: np.searchsorted(t, steps_ns, side="right") - 1 for iid, (t, _) in marks.items()}
    k, cash, book = 0, float(START_BALANCE), {}   # book: instrument -> [signed qty, signed cost of the open part]
    for i, t in enumerate(steps_ns):
        while k < len(fills) and fills[k][0] <= t:
            _, _, iid, q, px, comm = fills[k]
            k += 1
            if iid not in marks:
                continue
            mult = mults.get(iid, 1.0)
            cash -= comm
            qty, cost = book.get(iid, (0.0, 0.0))
            if qty == 0 or (qty > 0) == (q > 0):
                qty, cost = qty + q, cost + q * px
            else:
                part = min(abs(q), abs(qty)) * (1 if q > 0 else -1)
                avg = cost / qty
                cash += (px - avg) * (-part) * mult
                qty, cost = qty + part, cost + part * avg
                rest = q - part
                if abs(qty) < 1e-12:
                    qty, cost = 0.0, 0.0
                if rest:
                    qty, cost = rest, rest * px
            book[iid] = (qty, cost)
        value = cash
        for iid, (qty, cost) in book.items():
            if qty:
                j = idx[iid][i]
                mark = marks[iid][1][j] if j >= 0 else cost / qty
                value += (mark - cost / qty) * qty * mults.get(iid, 1.0)
        eq[i] = value
    return eq


# ---------------------------------------------------------------- one strategy class

def run_one(cls, mod, uni: Universe, bars: _Bars, text: str, tree, want_trades: bool) -> dict:
    res = {"class": cls.__name__, "status": "error", "instrument": uni.main_id}
    stage = "config"
    subs = None
    try:
        strat, missing, used = new_strategy(cls, mod, uni, text, tree)
        if missing:
            res.update(status="config_required", missing=missing)
            return res
        if used:
            res["from_file"] = used
        stage = "dry run"
        subs = Subscriptions(cls)
        tf0 = timeframe_for(text)
        tf0 = tf0 if tf0 in CORPUS_TF.values() else "1d"
        main_sym = uni.items[uni.main_id][1]
        engine = new_engine(uni)
        q, _, _, _, _ = market_data(uni.main, bars.frame(main_sym, tf0).head(DRY_BARS), tf_seconds_of(tf0), None,
                                    bars, main_sym)
        engine.add_data(q)
        engine.add_strategy(strat)
        seed_draws()
        engine.run()
        engine.dispose()
        res["subscriptions"] = {"bar_types": sorted({str(b) for b in subs.bar_types}),
                                "quote_ticks": sorted(subs.quotes), "trade_ticks": sorted(subs.trades)}
        foreign = sorted(i for i in subs.instruments() if not uni.has(i))
        if foreign:
            res["foreign_subscriptions"] = foreign
        stage = "data"
        tf = tick_frame(subs, uni, text)
        fed = [uni.main_id] + sorted(i for i in subs.instruments() if uni.has(i) and i != uni.main_id)
        data, marks, counts = [], {}, Counter()
        for iid in fed:
            inst, sym = uni.items[iid]
            frame = bars.frame(sym, tf).tail(ARGS.max_bars).reset_index(drop=True)
            quotes, trades, ext, close_ns, closes = market_data(inst, frame, tf_seconds_of(tf), subs, bars, sym)
            data += [d for d in (quotes, trades, ext) if d]
            marks[iid] = (close_ns, closes)
            counts.update(quote_ticks=len(quotes), trade_ticks=len(trades), external_bars=len(ext))
        res.update(tick_tf=tf, fed=fed, **counts)
        stage = "config"
        strat, _, _ = new_strategy(cls, mod, uni, text, tree)
        stage = "run"
        engine = new_engine(uni)
        for d in data:
            engine.add_data(d)
        engine.add_strategy(strat)
        seed_draws()
        engine.run()
        stage = "collect"
        mults = {iid: float(inst.multiplier) for iid, (inst, _) in uni.items.items()}
        cur = account_currency([uni.main])
        fills = fills_of(engine)
        same = {iid for iid in marks if str(uni.items[iid][0].quote_currency) == str(cur)}
        excluded = sorted({f[2] for f in fills} - same)
        closed, open_pos = trades_from_fills(fills, mults)
        steps_ns, _ = marks[uni.main_id]
        eq = equity_curve(fills, steps_ns, {k: v for k, v in marks.items() if k in same}, mults)
        peak = np.maximum.accumulate(eq) if len(eq) else eq
        dd = peak - eq
        i = int(np.argmax(dd)) if len(dd) else 0
        acct_end = {}
        for venue, insts in uni.venues().items():
            acct = engine.portfolio.account(Venue(venue))
            c = account_currency(insts)
            acct_end[venue] = round(float(acct.balance_total(c).as_double()), 2) if acct else None
        orders = Counter(o.status_string() for o in engine.cache.orders())
        o_idx = np.searchsorted(steps_ns, [t["open"] for t in closed])
        c_idx = np.searchsorted(steps_ns, [t["close"] for t in closed])
        res.update({
            "status": "ok", "trades": len(closed), "wins": sum(1 for t in closed if t["net"] > 0),
            "net": round(float(eq[-1]) - START_BALANCE, 2) if len(eq) else 0.0,
            "closed_pnl": round(sum(t["net"] for t in closed), 2), "start_value": START_BALANCE,
            "currency": str(cur),
            "equity_dd": round(float(dd[i]), 2) if len(dd) else 0.0,
            "equity_dd_pct_start": round(float(dd[i]) / START_BALANCE * 100, 2) if len(dd) else 0.0,
            "dd_at": str(pd.Timestamp(int(steps_ns[i]), unit="ns", tz="UTC")) if len(dd) else "",
            "steps": len(eq), "days": round((steps_ns[-1] - steps_ns[0]) / NS / 86400, 1) if len(eq) > 1 else 0.0,
            "orders": dict(orders), "fills": len(fills),
            "open_at_end": sum(1 for v in open_pos.values() if v is not None), "account_end": acct_end})
        if excluded:
            res["equity_excludes"] = excluded
        if ARGS.equity:
            res["_equity"] = ([pd.Timestamp(int(t), unit="ns", tz="UTC").to_pydatetime() for t in steps_ns],
                              [float(x) for x in eq])
        if want_trades:
            ts = lambda n: str(pd.Timestamp(int(n), unit="ns", tz="UTC").tz_localize(None))  # noqa: E731
            res["trade_list"] = [[ts(t["open"]), ts(t["close"]), t["instrument"], round(t["entry"], 8),
                                  round(t["net"], 4), int(c_idx[k] - o_idx[k]),
                                  "long" if t["dir"] > 0 else "short", round(t["largest"], 8),
                                  round(t["exit"], 8), round(t["comm"], 6), round(t["units"], 8)]
                                 for k, t in enumerate(closed)]
        engine.dispose()
    except BaseException as e:  # noqa: BLE001 - a strategy may fail anywhere; the result says where
        if isinstance(e, KeyboardInterrupt):
            raise
        res.update(stage=stage, error=describe_exc(e))
    finally:
        if subs is not None:
            subs.restore()
    return res


# ---------------------------------------------------------------- the file

class _Capped(io.TextIOBase):
    """stdout into a file, at most `cap` characters (the rest counted)"""

    def __init__(self, path: Path, cap: int):
        self.f = open(path, "w", encoding="utf-8", errors="replace")
        self.cap, self.n, self.dropped = cap, 0, 0

    def write(self, s):
        if self.n < self.cap:
            self.f.write(s[: self.cap - self.n])
        self.dropped += max(0, len(s) - max(0, self.cap - self.n))
        self.n += len(s)
        return len(s)

    def flush(self):
        self.f.flush()


def own_package(folder: str | None) -> str:
    """[RELATIVE-IMPORTS] three nested synthetic packages for the file (from .x / ..x / ...x import y): the innermost
    searches the repository module folder, all of them end at the placeholder finder; returns the innermost name"""
    names = ["_ql_file0", "_ql_file0._ql_file1", "_ql_file0._ql_file1._ql_file2"]
    for i, name in enumerate(names):
        pkg = types.ModuleType(name)
        pkg.__path__ = [folder] if folder and i == len(names) - 1 else []
        pkg.__package__ = name
        sys.modules[name] = pkg
    return names[-1]


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        tree = None
    symbol = symbols_for(text)[0]
    bars = _Bars(Path(ARGS.bars), symbol)
    os.chdir(run_dir)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    prices = Prices(bars, timeframe_for(text), ARGS.max_bars)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    sandbox.install(run_dir)
    # [REAL-NAMES] a shim run answers missing nautilus_trader modules as the original's run does
    finder = install_missing_finder(ARGS.file, None if REFERENCE else load_real_names(REAL_NAMES))
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = _Capped(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = own_package(modules)
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        seed_draws()
        spec.loader.exec_module(mod)
    except BaseException as e:  # noqa: BLE001 - the file's own main may fail; its classes may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    classes = leaf_strategies(mod)
    out["classes_found"] = [c.__name__ for c in classes]
    out["placeholder_modules"] = finder.used
    out["symbol"] = symbol
    uni = Universe(text, bars, symbol, vars(mod))
    out["instruments"] = {iid: sym for iid, (_, sym) in uni.items.items()}
    if uni.unbuilt:
        out["instruments_unbuilt"] = uni.unbuilt
    if classes:
        out["mode"] = "own"
        out["results"] = [run_one(c, mod, uni, bars, text, tree, ARGS.trades) for c in classes]
        out["status"] = "ok" if any(r["status"] == "ok" for r in out["results"]) else (
            "config_required" if all(r["status"] == "config_required" for r in out["results"]) else "error")
    elif "main_error" in out:
        out["stage"] = "import"
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    if bars.substituted:
        out["substituted"] = bars.substituted
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--max-bars", type=int, default=20000)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = ap.parse_args()
    main()
