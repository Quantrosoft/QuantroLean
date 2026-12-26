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
"""Corpus worker for hummingbot scripts: one file, one process, result.json in the run folder.

usage: python -I run_hummingbot.py --file <script.py> --run-dir <folder> [--bars <folder>] [--days N] [--trades]
                                   [--equity] [--modules <folder>] [--libs <folder>]

The shim packages (src/Shims/Python) come first on sys.path, so `hummingbot` is QuantroLean's.

Differential test: with the environment variable QL_HB_REFERENCE set to the folder of an original hummingbot build
(<folder>/src: the source distribution with its Cython modules built in place, <folder>/site: the libraries it
installs), that package is imported instead of the shim's and the file runs the same way on the same bars. The
result names the engine ("reference" / "shim") and the hummingbot version.

What a run is - the same for both engines, everything below goes through the engine's own public classes:
- Script [HB-SCRIPT]: the file runs once as __main__ under the sandbox (quantrolean_shims.sandbox). The script class
  is picked as hummingbot's loader picks it (client trading core, load_script_class): the first member, by name, of
  the module that is a subclass of ScriptStrategyBase other than ScriptStrategyBase, DirectionalStrategyBase and
  StrategyV2Base. A config class (a subclass of BaseClientModel other than BaseClientModel and StrategyV2ConfigBase)
  is built with its defaults and handed to the script's init_markets and constructor, as a config file made with
  hummingbot's defaults would be; a setting without a default is answered as for a controller (markets: the exchange and
  pair its other settings name, else binance_perpetual, BTC-USDT) and named in `asked` [ASKED]. Without a config class
  the script gets its connectors only.
- Controller [CONTROLLER]: a file without a script class that holds a controller (a subclass of ControllerBase other
  than the framework's three bases) runs under a StrategyV2Base that adds nothing of its own, with the controller as
  its only one - what hummingbot's script for controllers does. Its config class is built with its defaults; a
  setting without one gets what the framework's own controllers preset (binance_perpetual, 3m) or the corpus has
  (BTC-USDT), 500 candles back, and is named in `asked`. The markets are those the config adds, else those of its candles.
- Exchanges [HB-PAPER]: every connector of the script's `markets` is a MockPaperExchange (hummingbot's paper
  exchange with a settable order book), fees 0.1 % maker and taker. Its balances: 5000 of each quote asset and 5000
  quote worth of each base asset at the first price (start value 10000 for one pair).
- Prices [HB-PRICES]: the corpus 1-minute bars (quantrolean_shims/bars.py) of BTCUSD for a pair whose base is BTC /
  WBTC, of ETHUSD for ETH / WETH, of BTCUSD for every other pair. The clock runs in backtest mode with a 15 s tick,
  four ticks per minute along the bar's path: open, low, high, close for a rising bar, open, high, low, close for a
  falling one. Before each tick every pair gets a fresh balanced order book around that price
  (set_balanced_order_book): 10 levels a side, 1 bp apart (best bid / ask half a step from the price), 10 million
  quote worth a level, so a market order fills at the best level and a limit order fills at its own price once the
  other side of the book reaches it (the paper exchange's own rules).
- Candles [HB-CANDLES]: CandlesFactory.get_candle returns a feed of the engine's own CandlesBase that the worker
  fills from the same 1-minute bars, any connector: max_records candles of the asked interval, the last one the
  forming candle up to the current tick (its close the tick's price, its volume the minute volumes so far, a
  quarter of the current minute's per tick), quote volume = volume x close, trade count and taker volumes 0.
- Time [HB-LOOP]: everything runs in one asyncio event loop whose clock is the backtest clock: after each tick the
  loop runs the tasks that are ready and the timers that are due (an asyncio.sleep of the strategy ends when that
  much backtest time has passed, never on the wall clock).
- Data time [HB-DATA-TIME]: live, a tick comes when the wall clock reaches it, so time.time() is the tick's time;
  many scripts time their refreshes and order ages with it. While the file runs, time.time() returns the backtest
  clock's time (from the script's construction on: the start of the window, one tick before the first). Wall-clock
  dates of datetime.now() and pandas' Timestamp.now() stay real (scripts use them mostly for file names and status
  text).
- Window: the last --days days of the bars (default 7), the candles before it fill the feeds.
- The application object hummingbot notifies (HummingbotApplication.main_application) is a stand-in that counts
  the notifications.

Result per script: status ok / error (an error before the first tick: import, config, construction), the errors
the clock logged while ticking (hummingbot's clock logs an exception of a tick and goes on: tick_errors, the first
one with where it lies), the fills (OrderFilled events of the exchanges), trades = the fills matched first in first
out per exchange and pair (a sell before any buy opens a short), net = their result after fees, the equity of the
balances at every tick (quote assets at 1, base assets at the pair's price), its largest drawdown from a peak
(equity_dd, measured at the ticks, so at the minutes' highs and lows) and the end value. --trades keeps the trade
list (entry time, exit time, long / short, quantity, entry price, exit price, result after fees, fees, connector,
pair) and the fill list, --equity writes the daily equity (at each day's last tick) beside result.json."""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import inspect
import io
import json
import logging
import os
import sys
import time
import traceback
import warnings
from collections import deque
from decimal import Decimal
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_HB_REFERENCE") or ""
if REFERENCE:
    sys.path.insert(0, str(Path(REFERENCE) / "site"))
    sys.path.insert(0, str(Path(REFERENCE) / "src"))
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             flush_equity, install_missing_finder, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, source_spec,
                                             utf8_output)

OWN_PACKAGES = ("hummingbot", "quantrolean_shims", "pandas_ta", "talib", "ta", "finta")
FEE = Decimal("0.001")
QUOTE_START = 5000.0
TICK = 15.0
SUBSTEPS = 4
LEVELS = 10
STEP = 0.0001          # book level distance as a fraction of the price
LEVEL_QUOTE = 1e7      # quote worth of one book level
YIELDS = 8             # loop passes after each tick
BARS_OF_BASE = {"BTC": "BTCUSD", "WBTC": "BTCUSD", "ETH": "ETHUSD", "WETH": "ETHUSD"}


def where(path: str) -> str:
    """[HB-WHERE] "reference" is hummingbot's own code only; the libraries of the reference site are "library". A frame
    of one of hummingbot's Cython modules names its source relative to the package root ("hummingbot/.../x.pyx"):
    that is hummingbot's own code too."""
    if REFERENCE and not os.path.isabs(path) and Path(path).parts[:1] == ("hummingbot",):
        return "reference"
    p = os.path.abspath(path)
    if REFERENCE and p.startswith(os.path.abspath(REFERENCE)):
        rel = Path(os.path.relpath(p, os.path.abspath(REFERENCE))).parts
        return "reference" if rel[:2] == ("src", "hummingbot") else "library"
    if p.startswith(str(SHIM_ROOT)):
        return "shim"
    if p == os.path.abspath(ARGS.file):
        return "strategy"
    return "library"


# [HB-CYTHON-NAME] shim functions that stand for a lookup hummingbot's Cython classes do in C, without a Python
# frame: an exception they raise lies where the caller made the lookup, as it does with the original
C_LEVEL_FRAMES = {("mock_paper_exchange.py", "__getattr__")}


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    while len(tb) > 1 and (os.path.basename(tb[-1].filename), tb[-1].name) in C_LEVEL_FRAMES \
            and where(tb[-1].filename) == "shim":
        tb = traceback.StackSummary.from_list(list(tb)[:-1])
    inner = tb[-1] if tb else None
    strat = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    own_syntax = isinstance(e, SyntaxError) and e.filename and os.path.abspath(e.filename) == os.path.abspath(ARGS.file)
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(
        e, sandbox.SandboxViolation) else ("strategy" if own_syntax else (where(inner.filename) if inner else "?"))
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


class VirtualLoop(asyncio.SelectorEventLoop):
    """[HB-LOOP] an event loop whose time is the backtest clock's"""

    def __init__(self):
        super().__init__()
        self.now = 0.0

    def time(self):
        return self.now


class TickErrors(logging.Handler):
    """the exceptions hummingbot logs while the clock ticks (the clock logs one and goes on)"""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.count, self.first, self.kinds = 0, None, {}

    def emit(self, record):
        exc = record.exc_info[1] if record.exc_info else None
        if exc is None:
            return
        self.count += 1
        d = describe_exc(exc)
        key = f"{d['type']}: {d['msg'][:120]} @{d['where']}"
        self.kinds[key] = self.kinds.get(key, 0) + 1
        if self.first is None:
            self.first = d


class App:
    """stand-in for HummingbotApplication.main_application(): counts what the strategy notifies"""

    _mqtt = None   # no remote control

    def __init__(self):
        self.notified = 0

    def notify(self, msg):
        self.notified += 1

    def add_application_warning(self, app_warning):
        self.notified += 1


def load_minutes(folder: Path, sym: str) -> dict:
    z = np.load(folder / f"{sym}_1m.npz")
    return {k: z[k] for k in ("time", "o", "h", "l", "c", "v")} | {"time": z["time"].astype(np.int64)}


def minute_path(o, h, l, c) -> tuple:
    return (o, l, h, c) if c >= o else (o, h, l, c)


def feed_class(base, network_status):
    """[HB-CANDLES] the engine's own CandlesBase, filled by the worker"""

    class QLFeed(base):
        def __init__(self, trading_pair, interval="1m", max_records=150, connector=""):
            self._ql_connector = connector
            super().__init__(trading_pair, interval, max_records)

        @property
        def name(self):
            return f"{self._ql_connector}_{self._trading_pair}"

        @property
        def rate_limits(self):
            return []

        @property
        def intervals(self):
            return {k: k for k in base.interval_to_seconds}

        def get_exchange_trading_pair(self, trading_pair):
            return trading_pair.replace("-", "")

        async def check_network(self):
            return network_status.CONNECTED

        async def start_network(self):
            pass

        async def stop_network(self):
            pass

    return QLFeed


class FeedFiller:
    """the rows of one feed: completed candles of the interval from the 1-minute bars, the forming one per tick"""

    def __init__(self, feed, bars: dict, start_i: int):
        self.feed = feed
        self.bars = bars
        self.iv = max(int(feed.interval_in_seconds), 1)
        self.open_time = None
        self.done = None     # (o, h, l, v) of the completed minutes of the forming candle
        t = bars["time"]
        first = int(t[start_i]) // self.iv * self.iv if self.iv >= 60 else int(t[start_i])
        rows = []
        if self.iv >= 60:
            keys = t[:start_i] // self.iv * self.iv
            lo = int(np.searchsorted(keys, first))   # the first minute of the forming candle
            hi = start_i
            # the completed candles before the forming one, max_records - 1 of them
            ks, idx = np.unique(keys[:lo], return_index=True)
            ends = list(idx[1:]) + [lo]
            keep = max(int(feed.max_records) - 1, 0)
            for k, a, b in list(zip(ks, idx, ends))[len(ks) - keep:] if keep else []:
                rows.append(self.row(k, bars["o"][a], bars["h"][a:b].max(), bars["l"][a:b].min(), bars["c"][b - 1],
                                     float(bars["v"][a:b].sum())))
            if hi > lo:   # the forming candle's minutes before the window
                self.open_time = first
                self.done = (float(bars["o"][lo]), float(bars["h"][lo:hi].max()), float(bars["l"][lo:hi].min()),
                             float(bars["v"][lo:hi].sum()))
        feed._candles.clear()
        feed._candles.extend(rows)

    @staticmethod
    def row(ts, o, h, l, c, v):
        return [float(ts), float(o), float(h), float(l), float(c), float(v), float(v) * float(c), 0.0, 0.0, 0.0]

    def tick(self, T: float, i: int, k: int, path: tuple):
        b = self.bars
        price = path[k]
        if self.iv < 60:
            self.feed._candles.append(self.row(T, price, price, price, price, 0.0))
            return
        key = int(b["time"][i]) // self.iv * self.iv
        if key != self.open_time:
            self.open_time, self.done = key, None
        part_h, part_l = max(path[:k + 1]), min(path[:k + 1])
        part_v = float(b["v"][i]) * (k + 1) / SUBSTEPS
        if self.done is None:
            o, h, l, v = path[0], part_h, part_l, part_v
        else:
            o, h, l, v = self.done[0], max(self.done[1], part_h), min(self.done[2], part_l), self.done[3] + part_v
        r = self.row(key, o, h, l, price, v)
        c = self.feed._candles
        if c and c[-1][0] == key:
            c[-1] = r
        else:
            c.append(r)
        if k == SUBSTEPS - 1:   # the minute is complete
            self.done = (o, max(h, float(b["h"][i])), min(l, float(b["l"][i])), (self.done[3] if self.done else 0.0)
                         + float(b["v"][i]))



def warm_libs(text: str) -> list:
    """[HB-WARM] before the sandbox: the libraries an indicator call loads on first use (pandas_ta imports talib
    inside the indicator, talib imports polars, polars loads a system library to read the CPU flags) are loaded, and
    every pandas_ta indicator the file calls (`.ta.<name>(`) runs once with its defaults on 400 rising candles"""
    import re
    names = sorted(set(re.findall(r"\.ta\.([A-Za-z_]\w*)\s*\(", text)))
    for lib in ("talib", "polars", "pandas_ta"):
        try:
            __import__(lib)
        except Exception:  # noqa: BLE001 - a library this engine lacks: the file reports it
            pass
    done = []
    if names and "pandas_ta" in sys.modules:
        x = np.linspace(100.0, 140.0, 400) + np.sin(np.arange(400.0))
        df = pd.DataFrame({"open": x, "high": x + 1.0, "low": x - 1.0, "close": x + 0.5, "volume": np.full(400, 10.0)})
        for name in names:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    getattr(df.copy().ta, name)()
                done.append(name)
            except Exception:  # noqa: BLE001 - only loading counts here
                pass
    return done


def pick_script_class(mod, bases):
    """hummingbot's loader rule (trading core load_script_class)"""
    script_base, excluded = bases
    for _name, member in inspect.getmembers(mod):
        if inspect.isclass(member) and issubclass(member, script_base) and member not in excluded:
            return member
    return None


def pick_config_class(mod, bases):
    cfg_base, excluded = bases
    for _name, member in inspect.getmembers(mod):
        if inspect.isclass(member) and issubclass(member, cfg_base) and member not in excluded:
            return member
    return None


CONTROLLER_BASES = ("ControllerBase", "MarketMakingControllerBase", "DirectionalTradingControllerBase")
ASKED = {"connector": "binance_perpetual", "connector_name": "binance_perpetual", "exchange": "binance_perpetual",
         "trading_pair": "BTC-USDT", "candle_interval": "3m", "candles_interval": "3m", "interval": "3m", "bars_back": 500,
         "max_records": 500}


def checked_defaults(config_class, values: dict) -> dict:
    """hummingbot writes every setting to the config file and reads it back: the checks of a setting see its default too"""
    rules, out = config_class.__pydantic_decorators__, dict(values)
    checked = {f for d in [*rules.field_validators.values(), *rules.validators.values()] for f in d.info.fields}
    for name, field in config_class.model_fields.items():
        if name in checked and name not in out and not field.is_required():
            out[name] = field.get_default(call_default_factory=True)
    return out


def asked_config(cfg_cls, res: dict):
    """[ASKED] the config of a script with its defaults; the settings hummingbot asks its user for are answered as those of a controller"""
    fields, values = getattr(cfg_cls, "model_fields", None) or {}, {}

    def own(*names):
        return next((fields[n].default for n in names if n in fields and isinstance(fields[n].default, str) and fields[n].default), None)
    for name, field in fields.items():
        if not field.is_required():
            continue
        if name == "markets":
            values[name] = {own("connector", "connector_name", "exchange") or ASKED["exchange"]: {own("trading_pair") or ASKED["trading_pair"]}}
        elif name in ("candles_config", "controllers_config"):
            values[name] = []
        elif name in ASKED:
            values[name] = ASKED[name]
    if values:
        res["asked"] = {k: str(v) for k, v in values.items()}
    if fields:
        try:
            return cfg_cls(**checked_defaults(cfg_cls, values))
        except ValueError:          # a check that takes only what the prompt gives
            pass
    return cfg_cls(**values)


def controller_script(mod, stem: str, out: dict):
    """[CONTROLLER] (script class, function that makes its config) for a module that holds a controller, else (None, None)"""
    from hummingbot.strategy.strategy_v2_base import StrategyV2Base, StrategyV2ConfigBase
    from hummingbot.strategy_v2.controllers.controller_base import ControllerBase, ControllerConfigBase
    classes = [m for _name, m in inspect.getmembers(mod) if inspect.isclass(m)]
    controller = next((c for c in classes if issubclass(c, ControllerBase) and c.__name__ not in CONTROLLER_BASES), None)
    bases = [b + "Config" for b in CONTROLLER_BASES] + [b.replace("Base", "ConfigBase") for b in CONTROLLER_BASES]
    config_class = next((c for c in classes if issubclass(c, ControllerConfigBase) and c.__name__ not in bases), None)
    if controller is None or config_class is None:
        return old_controller_script(mod, classes, out)
    values = {"id": stem[:12], "controller_name": stem[:12]}
    for name, field in config_class.model_fields.items():
        if field.is_required() and name not in values:
            if name not in ASKED:
                raise ValueError(f"the controller's setting {name} has no default")
            values[name] = ASKED[name]
    out["asked"] = {k: v for k, v in values.items() if k in ASKED}
    settings = config_class(**checked_defaults(config_class, values))

    class Config(StrategyV2ConfigBase):
        def load_controller_configs(self):
            return [settings]

    class Controllers(StrategyV2Base):
        @classmethod
        def init_markets(cls, config):
            super().init_markets(config)
            if not cls.markets:
                for c in settings.candles_config:
                    cls.markets.setdefault(c.connector, set()).add(c.trading_pair)

        def create_actions_proposal(self):
            return []

        def stop_actions_proposal(self):
            return []

    Controllers.__name__ = Controllers.__qualname__ = controller.__name__
    return Controllers, lambda: Config(markets={}, candles_config=[])


def old_controller_script(mod, classes: list, out: dict):
    """[OLD-COMPONENTS] the same for a controller of 1.18 to 1.22, whose order levels were set in the script that ran it: here
    those of the two examples hummingbot shipped"""
    old = sys.modules.get("hummingbot.smart_components")
    if old is None:
        return None, None
    controller = next((c for c in classes if issubclass(c, old.ControllerBase) and c.__module__ == mod.__name__), None)
    config_class = next((c for c in classes if issubclass(c, old.ControllerConfigBase) and c.__module__ == mod.__name__), None)
    if controller is None or config_class is None or controller.__name__ in CONTROLLER_BASES:
        return None, None
    from hummingbot.core.data_type.common import OrderType, TradeType
    from hummingbot.data_feed.candles_feed.data_types import CandlesConfig
    from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
    making = not issubclass(controller, old.DirectionalTradingControllerBase)
    barriers = old.TripleBarrierConf(
        stop_loss=Decimal("0.03") if making else Decimal("0.01"), take_profit=Decimal("0.02") if making else Decimal("0.06"),
        time_limit=60 * 60 * 24, trailing_stop_activation_price_delta=Decimal("0.002") if making else Decimal("0.01"),
        trailing_stop_trailing_delta=Decimal("0.0005") if making else Decimal("0.004"),
        open_order_type=OrderType.LIMIT if making else OrderType.MARKET)
    levels = [old.OrderLevel(level=i, side=side, order_amount_usd=Decimal(usd), spread_factor=Decimal(spread), cooldown_time=15,
                             order_refresh_time=300, triple_barrier_conf=barriers)
              for side in (TradeType.BUY, TradeType.SELL)
              for i, (usd, spread) in enumerate([("20", "1.0"), ("50", "2.5")] if making else [("15", "0")])]
    conn, pair = ASKED["exchange"], ASKED["trading_pair"]
    out["asked"] = {"exchange": conn, "trading_pair": pair, "interval": ASKED["interval"], "order_levels": len(levels)}
    settings = config_class(exchange=conn, trading_pair=pair, order_levels=levels, candles_config=[
        CandlesConfig(connector=conn, trading_pair=pair, interval=ASKED["interval"], max_records=ASKED["max_records"])])
    handler = old.MarketMakingExecutorHandler if making else old.DirectionalTradingExecutorHandler

    class OldController(ScriptStrategyBase):
        markets = {conn: {pair}}

        def __init__(self, connectors):
            super().__init__(connectors)
            self.executor_handler = handler(strategy=self, controller=controller(config=settings))

        def on_tick(self):
            if self.executor_handler.status == old.ExecutorHandlerStatus.NOT_STARTED:
                self.executor_handler.start()

    OldController.__name__ = OldController.__qualname__ = controller.__name__
    return OldController, None


class PaperOrders:
    """[PAPER-ORDERS] the trading rules and the order tracker of a live connector for the paper exchange: every executor asks for
    them. The rules are those of BTC-USDT on the largest exchange in round numbers: steps of 0.00001 coins, at least 5 quote."""

    def __init__(self, ex, pairs):
        from hummingbot.connector.trading_rule import TradingRule
        from hummingbot.core.data_type.common import TradeType
        from hummingbot.core.data_type.in_flight_order import InFlightOrder, OrderState, TradeUpdate
        from hummingbot.core.event.events import MarketEvent
        self.orders = {}
        self.all_orders = self.orders
        step = Decimal("0.00001")
        ex.trading_rules = {p: TradingRule(p, min_order_size=step, min_price_increment=Decimal("0.01"), min_base_amount_increment=step,
                                           min_notional_size=Decimal("5")) for p in pairs}
        ex._order_tracker = self

        place = ex._place

        def placed(is_buy, trading_pair, amount, order_type, price):   # known from the moment it is sent, like on a live connector
            order_id = place(is_buy, trading_pair, amount, order_type, price)
            self.orders[order_id] = InFlightOrder(order_id, trading_pair, order_type, TradeType.BUY if is_buy else TradeType.SELL,
                                                  ex.c_quantize_order_amount(trading_pair, amount), ex.current_timestamp, price=price,
                                                  exchange_order_id=order_id, initial_state=OrderState.PENDING_CREATE)
            return order_id

        ex._place = placed

        def created(e):
            o = self.orders.get(e.order_id)
            if o is not None and o.current_state == OrderState.PENDING_CREATE:
                o.current_state = OrderState.OPEN

        def filled(e):
            o = self.orders.get(e.order_id)
            if o is not None:
                o.update_with_trade_update(TradeUpdate(f"{e.order_id}_{len(o.order_fills)}", e.order_id, e.order_id, e.trading_pair,
                                                       e.timestamp, e.price, e.amount, e.price * e.amount, e.trade_fee))

        def ended(state):
            def f(e):
                if e.order_id in self.orders:
                    self.orders[e.order_id].current_state = state
            return f

        first = {MarketEvent.BuyOrderCreated.value: created, MarketEvent.SellOrderCreated.value: created,
                 MarketEvent.OrderFilled.value: filled, MarketEvent.BuyOrderCompleted.value: ended(OrderState.FILLED),
                 MarketEvent.SellOrderCompleted.value: ended(OrderState.FILLED),
                 MarketEvent.OrderCancelled.value: ended(OrderState.CANCELED), MarketEvent.OrderFailure.value: ended(OrderState.FAILED)}
        trigger = ex.c_trigger_event

        def tracked_first(tag, event):   # a listener that asks for the order finds the event already in it
            if tag in first:
                first[tag](event)
            trigger(tag, event)

        ex.c_trigger_event = tracked_first

    def fetch_order(self, client_order_id=None, exchange_order_id=None):
        return self.orders.get(client_order_id or exchange_order_id)


def perpetual(ex):
    """[PERPETUAL] what a script asks a futures connector and the paper exchange, a spot one, does not have: the collateral is
    the quote asset, a fee does not depend on whether the order opens or closes; position mode and leverage change nothing,
    the balances carry both directions"""
    for name in ("set_position_mode", "set_leverage"):
        if not hasattr(ex, name):
            setattr(ex, name, lambda *a, **k: None)
    for name in ("get_buy_collateral_token", "get_sell_collateral_token"):
        if not hasattr(ex, name):
            setattr(ex, name, lambda trading_pair: trading_pair.split("-")[1])
    if not hasattr(ex, "account_positions"):
        ex.account_positions = {}
    fee = ex.get_fee
    ex.get_fee = lambda *a, position_action=None, **k: fee(*a, **k)


def fifo_trades(fills: list) -> list:
    """fills [ts, connector, pair, side, price, amount, fee] -> trades [entry ts, exit ts, side, qty, entry, exit,
    pnl, fee, connector, pair] first in first out per connector and pair"""
    books, out = {}, []
    for ts, conn, pair, side, px, qty, fee in fills:
        lots = books.setdefault((conn, pair), deque())
        sign = 1 if side == "BUY" else -1
        rest, fee_rate = qty, fee / qty if qty else 0.0
        while rest > 1e-15 and lots and lots[0][3] != sign:
            lts, lpx, lqty, lsign, lfee_rate = lots[0]
            q = min(rest, lqty)
            fee_q = q * (lfee_rate + fee_rate)
            pnl = q * (px - lpx) * lsign - fee_q
            out.append([lts, ts, "long" if lsign > 0 else "short", q, lpx, px, pnl, fee_q, conn, pair])
            rest -= q
            if lqty - q > 1e-15:
                lots[0] = (lts, lpx, lqty - q, lsign, lfee_rate)
            else:
                lots.popleft()
        if rest > 1e-15:
            lots.append((ts, px, rest, sign, fee_rate))
    return out


async def run_script(env: dict, cls, cfg_cls, out: dict) -> dict:
    hb = env
    res = {"class": cls.__name__}
    stage = "config"
    try:
        config = None
        if cfg_cls is not None:
            config = asked_config(cfg_cls, res)
            cls.init_markets(config)
        stage = "markets"
        markets = {str(k): sorted(str(p) for p in v) for k, v in dict(cls.markets).items()}
        res["markets"] = markets
        if not markets:
            raise ValueError("the script names no markets")
        stage = "exchanges"
        fee_schema = hb["TradeFeeSchema"](maker_percent_fee_decimal=FEE, taker_percent_fee_decimal=FEE)
        bars, start_i, n = env["bars"], env["start_i"], env["n"]
        pairs = []   # (connector name, exchange, pair, bars symbol)
        exchanges = {}
        for conn, plist in markets.items():
            ex = hb["MockPaperExchange"](trade_fee_schema=fee_schema)
            exchanges[conn] = ex
            if "perpetual" in conn:
                perpetual(ex)
            if not REFERENCE:
                PaperOrders(ex, plist)
            quotes_done = set()
            for pair in plist:
                base_a, quote_a = pair.split("-")[:2]
                sym = BARS_OF_BASE.get(base_a.upper(), "BTCUSD")
                p0 = float(bars[sym]["o"][start_i[sym]])
                step = p0 * STEP
                ex.set_balanced_order_book(pair, p0, p0 - LEVELS * step, p0 + LEVELS * step, step, LEVEL_QUOTE / p0)
                if quote_a not in quotes_done:
                    ex.set_balance(quote_a, Decimal(str(QUOTE_START)))
                    quotes_done.add(quote_a)
                ex.set_balance(base_a, Decimal(str(QUOTE_START)) / Decimal(str(p0)))
                pairs.append((conn, ex, pair, sym, base_a, quote_a))
        res["pairs"] = [[c, p, s] for c, _, p, s, _, _ in pairs]
        fills = []

        def on_fill(conn):
            def f(event):
                try:
                    fee = event.trade_fee
                    pct = float(getattr(fee, "percent", 0) or 0)
                    flat = sum(float(getattr(x, "amount", 0) or 0) for x in (getattr(fee, "flat_fees", None) or []))
                    px, qty = float(event.price), float(event.amount)
                    fills.append([float(event.timestamp), conn, event.trading_pair, event.trade_type.name, px, qty,
                                  pct * px * qty + flat])
                except Exception as e:  # noqa: BLE001 - a fill the worker cannot read is still counted
                    fills.append([float(getattr(event, "timestamp", 0) or 0), conn, "?", "?", 0.0, 0.0, 0.0])
                    res.setdefault("fill_read_errors", repr(e)[:200])
            return f

        forwarders = []
        for conn, ex in exchanges.items():
            fw = hb["EventForwarder"](on_fill(conn))
            forwarders.append(fw)
            ex.add_listener(hb["MarketEvent"].OrderFilled, fw)
        stage = "construct"
        lead = pairs[0][3]
        times = bars[lead]["time"]
        T0 = float(times[start_i[lead]])
        asyncio.get_running_loop().now = T0 - TICK   # [HB-DATA-TIME] the clock's start time
        connectors = dict(exchanges)
        strategy = cls(connectors, config) if config is not None else cls(connectors)
        stage = "run"
        clock = hb["Clock"](hb["ClockMode"].BACKTEST, tick_size=TICK, start_time=T0 - TICK, end_time=float(times[-1]) + 60)
        for ex in exchanges.values():
            clock.add_iterator(ex)
        clock.add_iterator(strategy)
        loop = asyncio.get_running_loop()
        fillers = []
        idx = {s: start_i[s] for s in bars}
        eq_peak, dd, dd_at = None, 0.0, None
        eq_stamps, eq_close = [], []
        start_value = None
        last_price = {}
        for i in range(start_i[lead], n[lead]):
            tm = int(times[i])
            paths = {}
            for s in bars:   # the minute of every symbol at this time (a symbol without it keeps its last price)
                j = idx[s]
                bt = bars[s]["time"]
                while j < len(bt) and bt[j] < tm:
                    j += 1
                idx[s] = j
                if j < len(bt) and bt[j] == tm:
                    paths[s] = (j, minute_path(float(bars[s]["o"][j]), float(bars[s]["h"][j]), float(bars[s]["l"][j]),
                                               float(bars[s]["c"][j])))
            while len(fillers) < len(env["feeds"]):   # feeds made so far (in the file, its constructor, a tick)
                f = env["feeds"][len(fillers)]
                fillers.append(FeedFiller(f, bars[f._ql_sym], idx[f._ql_sym]))
            for k in range(SUBSTEPS):
                T = tm + k * TICK
                for s, (j, path) in paths.items():
                    last_price[s] = path[k]
                for conn, ex, pair, s, _b, _q in pairs:
                    p = last_price.get(s)
                    if p is None:
                        continue
                    step = p * STEP
                    ex.set_balanced_order_book(pair, p, p - LEVELS * step, p + LEVELS * step, step, LEVEL_QUOTE / p)
                for fl in fillers:
                    s = fl.feed._ql_sym
                    if s in paths:
                        fl.tick(T, paths[s][0], k, paths[s][1])
                loop.now = T
                clock.backtest_til(T)
                for _ in range(YIELDS):
                    await asyncio.sleep(0)
                eq = 0.0
                seen = set()
                for conn, ex, pair, s, base_a, quote_a in pairs:
                    if (conn, quote_a) not in seen:
                        eq += float(ex.get_balance(quote_a))
                        seen.add((conn, quote_a))
                    if (conn, base_a) not in seen:
                        eq += float(ex.get_balance(base_a)) * last_price.get(s, 0.0)
                        seen.add((conn, base_a))
                if start_value is None:
                    start_value = eq
                if eq_peak is None or eq > eq_peak:
                    eq_peak = eq
                if eq_peak - eq > dd:
                    dd, dd_at = eq_peak - eq, T
                if k == SUBSTEPS - 1:
                    eq_stamps.append(tm)
                    eq_close.append(eq)
        trades = fifo_trades(fills)
        res["status"] = "ok"
        res["fills"] = len(fills)
        res["trades"] = len(trades)
        res["net"] = round(sum(t[6] for t in trades), 2)
        res["fees"] = round(sum(f[6] for f in fills), 4)
        res["start_value"] = round(start_value or 0.0, 2)
        res["end_value"] = round(eq_close[-1] if eq_close else 0.0, 2)
        res["equity_dd"] = round(dd, 2)
        res["equity_dd_at"] = pd.Timestamp(dd_at, unit="s", tz="UTC").isoformat() if dd_at is not None else None
        res["equity_dd_pct_start"] = round(dd / start_value * 100, 2) if start_value else None
        if ARGS.equity:
            res["_equity"] = (pd.to_datetime(np.asarray(eq_stamps), unit="s"), np.asarray(eq_close))
        if ARGS.trades:
            iso = lambda x: pd.Timestamp(x, unit="s", tz="UTC").isoformat()  # noqa: E731
            res["trade_list"] = [[iso(t[0]), iso(t[1]), t[2], round(t[3], 10), round(t[4], 8), round(t[5], 8),
                                  round(t[6], 4), round(t[7], 4), t[8], t[9]] for t in trades]
            res["fill_list"] = [[iso(f[0]), f[1], f[2], f[3], round(f[4], 8), round(f[5], 10), round(f[6], 6)]
                                for f in fills]
        del forwarders
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        res.update({"status": "error", "stage": stage, "error": describe_exc(e)})
    return res


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    os.chdir(run_dir)
    logging.disable(logging.NOTSET)
    root = logging.getLogger()
    root.setLevel(logging.WARNING)
    for h in list(root.handlers):
        root.removeHandler(h)
    errors = TickErrors()
    root.addHandler(errors)
    loop = VirtualLoop()
    asyncio.set_event_loop(loop)
    errors_async = []
    loop.set_exception_handler(lambda lp, ctx: errors_async.append(ctx.get("exception") or ctx.get("message")))

    import hummingbot  # noqa: F401
    from hummingbot.connector.test_support.mock_paper_exchange import MockPaperExchange
    from hummingbot.core.clock import Clock, ClockMode
    from hummingbot.core.data_type.trade_fee import TradeFeeSchema
    from hummingbot.core.event.event_forwarder import EventForwarder
    from hummingbot.core.event.events import MarketEvent
    from hummingbot.core.network_iterator import NetworkStatus
    from hummingbot.data_feed.candles_feed.candles_base import CandlesBase
    from hummingbot.data_feed.candles_feed.candles_factory import CandlesFactory
    from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
    from hummingbot.strategy.directional_strategy_base import DirectionalStrategyBase
    from hummingbot.strategy.strategy_v2_base import StrategyV2Base, StrategyV2ConfigBase
    from hummingbot.client.config.config_data_types import BaseClientModel
    import hummingbot.client.hummingbot_application as hb_app
    if not REFERENCE:   # the application makes the recorder before it starts a strategy
        from hummingbot.connector.markets_recorder import MarketsRecorder
        MarketsRecorder(None, [], "", Path(ARGS.file).stem, None)
    version_file = Path(hummingbot.__file__).parent / "VERSION"
    out["hummingbot_version"] = version_file.read_text().strip() if version_file.is_file() else None
    app = App()
    hb_app.HummingbotApplication._main_app = app
    hummingbot.set_prefix_path(run_dir)   # [HB-PATHS] hummingbot's data folder (data_path()) in the run folder
    hummingbot.set_data_path(os.path.join(run_dir, "data"))
    os.makedirs(os.path.join(run_dir, "data"), exist_ok=True)

    folder = Path(ARGS.bars)
    bars = {s: load_minutes(folder, s) for s in ("BTCUSD", "ETHUSD")}
    start_i, n = {}, {}
    end = min(int(b["time"][-1]) for b in bars.values())
    for s, b in bars.items():
        n[s] = int(np.searchsorted(b["time"], end, side="right"))
        start_i[s] = int(np.searchsorted(b["time"], end - ARGS.days * 86400))
    out["window"] = {"first": pd.Timestamp(int(bars["BTCUSD"]["time"][start_i["BTCUSD"]]), unit="s", tz="UTC").isoformat(),
                     "last": pd.Timestamp(end, unit="s", tz="UTC").isoformat(),
                     "minutes": int(n["BTCUSD"] - start_i["BTCUSD"]), "tick_s": TICK}
    feeds = []
    Feed = feed_class(CandlesBase, NetworkStatus)

    def get_candle(cls, candles_config=None, trading_pair=None, interval="1m", max_records=500, connector=None):
        if hasattr(candles_config, "trading_pair"):
            connector, trading_pair = candles_config.connector, candles_config.trading_pair
            interval, max_records = candles_config.interval, candles_config.max_records
        else:   # [OLD-CANDLES] before CandlesConfig: get_candle(connector, trading_pair, interval, max_records)
            connector = connector or candles_config
        pair = str(trading_pair)
        f = Feed(pair, interval, max_records, str(connector))
        f._ql_sym = BARS_OF_BASE.get(pair.split("-")[0].upper(), "BTCUSD")
        feeds.append(f)
        return f

    CandlesFactory.get_candle = classmethod(get_candle)
    env = {"MockPaperExchange": MockPaperExchange, "Clock": Clock, "ClockMode": ClockMode,
           "TradeFeeSchema": TradeFeeSchema, "EventForwarder": EventForwarder, "MarketEvent": MarketEvent,
           "bars": bars, "start_i": start_i, "n": n, "feeds": feeds}

    from quantrolean_shims import compat
    compat.install(text)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    out["warmed"] = warm_libs(text)
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    if "hummingbot.smart_components.controllers" in text and modules:   # [OLD-COMPONENTS] a controller the platform shipped
        from hummingbot import smart_components
        smart_components.controllers.__path__.append(str(Path(modules) / "hummingbot" / "smart_components" / "controllers"))
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    wall_time = time.time
    t0 = wall_time()
    loop.now = float(bars["BTCUSD"]["time"][start_i["BTCUSD"]]) - TICK
    time.time = lambda: loop.now   # [HB-DATA-TIME]
    seed_draws()   # [SEEDED-DRAWS]; the paper exchange draws its order ids from random
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            spec.loader.exec_module(mod)
    except BaseException as e:  # noqa: BLE001 - the file's own setup may fail; its classes may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    cls = pick_script_class(mod, (ScriptStrategyBase, (ScriptStrategyBase, DirectionalStrategyBase, StrategyV2Base)))
    cfg_cls = pick_config_class(mod, (BaseClientModel, (BaseClientModel, StrategyV2ConfigBase)))
    out["classes_found"] = [cls.__name__] if cls else []
    out["config_class"] = cfg_cls.__name__ if cfg_cls else None
    if cls is None and "main_error" not in out:   # [CONTROLLER]
        try:
            cls, cfg_cls = controller_script(mod, Path(ARGS.file).stem, out)
        except Exception as e:  # noqa: BLE001 - a config that cannot be built is the file's error
            out["main_error"] = describe_exc(e)
        if cls is not None:
            out["classes_found"], out["controller"] = [cls.__name__], True
            sys.modules["__main__"] = mod   # the config finds its controller by importing its own module
    out["placeholder_modules"] = finder.used
    if cls is not None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = loop.run_until_complete(run_script(env, cls, cfg_cls, out))
        r["tick_errors"] = errors.count
        r["tick_error"] = errors.first
        r["tick_error_kinds"] = dict(sorted(errors.kinds.items(), key=lambda kv: -kv[1])[:8])
        r["async_errors"] = len(errors_async)
        r["notified"] = app.notified
        out["results"] = [r]
        out["status"] = r["status"]
    elif "main_error" in out:
        out["stage"] = "import"
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    time.time = wall_time
    out["seconds"] = round(time.time() - t0, 2)
    sandbox.suspend()
    sys.modules["__main__"] = worker_main
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
    ARGS = ap.parse_args()
    main()
