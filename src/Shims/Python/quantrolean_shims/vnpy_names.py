# MIT License
#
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
"""vn.py's CTA strategies (CtaTemplate, TargetPosTemplate, CtaSignal, BarGenerator, ArrayManager) without vn.py.

Written after vn.py's public documentation, for run_vnpy.py. modules() gives every import path the strategies of its versions
use: vnpy_ctastrategy, vnpy.app.cta_strategy, vnpy.trader.* (2 to 4) and vnpy.trader.app.ctaStrategy.*, ctaTemplate,
vtConstant ... (1, with its camelCase names and Python 2's habits).

[VNPY-FILLS] The engine's backtest on bars, as documented: a bar first meets the orders that wait - a limit order to buy
fills when the bar's low reaches it, at the better of its price and the bar's open; a stop order to buy when the high
reaches it, at the worse of the two; sales mirrored - then the strategy sees the bar. An order waits until it fills or is
cancelled. A market order does not exist: strategies send limit orders through the market.
"""
from __future__ import annotations

import ast
import bisect
import datetime as dt
import enum
import os
import re
import sys
import types

import numpy as np

from quantrolean_shims.quiet import Quiet, module


class _Open(enum.EnumMeta):
    """a constant only a copy of vn.py has is its own name"""

    def __getattr__(cls, name):
        if name.startswith("_") or not name.isupper():
            raise AttributeError(name)
        return types.SimpleNamespace(value=name, name=name)


class Text(str, enum.Enum, metaclass=_Open):
    """members that compare with the words of version 1 too"""

    def __str__(self):
        return str(self.value)


Direction = Text("Direction", {"LONG": "\u591a", "SHORT": "\u7a7a", "NET": "\u51c0"})
Offset = Text("Offset", {"NONE": "", "OPEN": "\u5f00", "CLOSE": "\u5e73", "CLOSETODAY": "\u5e73\u4eca", "CLOSEYESTERDAY": "\u5e73\u6628"})
Status = Text("Status", {"SUBMITTING": "\u63d0\u4ea4\u4e2d", "NOTTRADED": "\u672a\u6210\u4ea4", "PARTTRADED": "\u90e8\u5206\u6210\u4ea4", "ALLTRADED": "\u5168\u90e8\u6210\u4ea4",
                          "CANCELLED": "\u5df2\u64a4\u9500", "REJECTED": "\u62d2\u5355"})
OrderType = Text("OrderType", {"LIMIT": "\u9650\u4ef7", "MARKET": "\u5e02\u4ef7", "STOP": "STOP", "FAK": "FAK", "FOK": "FOK", "RFQ": "\u8be2\u4ef7"})
Interval = Text("Interval", {"MINUTE": "1m", "HOUR": "1h", "DAILY": "d", "WEEKLY": "w", "TICK": "tick"})
EngineType = Text("EngineType", {"LIVE": "\u5b9e\u76d8", "BACKTESTING": "\u56de\u6d4b"})
StopOrderStatus = Text("StopOrderStatus", {"WAITING": "\u7b49\u5f85\u4e2d", "CANCELLED": "\u5df2\u64a4\u9500", "TRIGGERED": "\u5df2\u89e6\u53d1"})
Product = Text("Product", {"EQUITY": "\u80a1\u7968", "FUTURES": "\u671f\u8d27", "OPTION": "\u671f\u6743", "INDEX": "\u6307\u6570", "FOREX": "\u5916\u6c47", "SPOT": "\u73b0\u8d27"})
BacktestingMode = enum.Enum("BacktestingMode", {"BAR": 1, "TICK": 2})


class _Exchanges(type):
    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return types.SimpleNamespace(value=name, name=name)

    def __call__(cls, name="LOCAL"):
        return types.SimpleNamespace(value=str(name), name=str(name))


class Exchange(metaclass=_Exchanges):
    pass


def _both(slot: str) -> property:
    return property(lambda self: getattr(self, slot), lambda self, v: setattr(self, slot, v))


class Data:
    """a bar, a tick, an order, a trade: what was not set answers with nothing"""
    symbol, exchange, gateway_name, interval = "", None, "BACKTESTING", None
    volume = turnover = open_interest = 0.0

    def __init__(self, **values):
        self.__dict__.update(values)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name.startswith(("bid_", "ask_", "last_", "limit_", "bidPrice", "askPrice", "bidVolume", "askVolume", "lastPrice", "lastVolume", "upperLimit", "lowerLimit")):
            return 0.0
        raise AttributeError(name)

    @property
    def vt_symbol(self):
        return f"{self.symbol}.{getattr(self.exchange, 'value', 'LOCAL')}"

    @vt_symbol.setter
    def vt_symbol(self, value):
        self.__dict__["symbol"] = str(value).split(".")[0]

    vtSymbol = vt_symbol
    openInterest = _both("open_interest")


class BarData(Data):
    __slots__ = ()
    open_price = high_price = low_price = close_price = 0.0
    datetime = None
    open, high, low, close = _both("open_price"), _both("high_price"), _both("low_price"), _both("close_price")

    @property
    def date(self):
        return self.datetime.strftime("%Y%m%d") if self.datetime else ""

    @date.setter
    def date(self, value):
        pass

    @property
    def time(self):
        return self.datetime.strftime("%H:%M:%S") if self.datetime else ""

    @time.setter
    def time(self, value):
        pass

    def __post_init__(self):
        pass


class TickData(BarData):
    pass


class OrderData(Data):
    traded = 0.0
    price = 0.0
    direction = offset = datetime = None
    status = Status.NOTTRADED
    orderid = vt_orderid = ""

    def is_active(self):
        return self.status in (Status.SUBMITTING, Status.NOTTRADED, Status.PARTTRADED)

    totalVolume, tradedVolume, orderID, vtOrderID, orderTime = _both("volume"), _both("traded"), _both("orderid"), _both("vt_orderid"), _both("datetime")
    vt_order_id, order_id, order_time = _both("vt_orderid"), _both("orderid"), _both("datetime")


class TradeData(Data):
    price = 0.0
    direction = offset = datetime = None
    orderid = tradeid = vt_orderid = vt_tradeid = ""

    dt = tradeTime = _both("datetime")
    orderID, tradeID, vtOrderID, vtTradeID = _both("orderid"), _both("tradeid"), _both("vt_orderid"), _both("vt_tradeid")
    trade_time = _both("datetime")
    vt_order_id, order_id, vt_trade_id, trade_id = _both("vt_orderid"), _both("orderid"), _both("vt_tradeid"), _both("tradeid")


class StopOrder(Data):
    price = 0.0
    direction = offset = datetime = None
    stop_orderid, strategy_name = "", ""
    status = StopOrderStatus.WAITING
    lock = net = False

    def __init__(self, **values):
        self.vt_orderids = []
        super().__init__(**values)

    stopOrderID = vt_order_id = _both("stop_orderid")
    vt_order_ids, order_time = _both("vt_orderids"), _both("datetime")


def round_to(value, target):
    return float(round(float(value) / target) * target) if target else float(value)


def floor_to(value, target):
    return float(np.floor(round(float(value) / target, 9)) * target)


def ceil_to(value, target):
    return float(np.ceil(round(float(value) / target, 9)) * target)


def _merged(into: BarData, bar: BarData) -> None:
    into.high_price, into.low_price = max(into.high_price, bar.high_price), min(into.low_price, bar.low_price)
    into.close_price = bar.close_price
    into.volume += bar.volume
    into.turnover += bar.turnover
    into.open_interest = bar.open_interest


def _first(bar: BarData, at=None) -> BarData:
    return BarData(symbol=bar.symbol, exchange=bar.exchange, gateway_name=bar.gateway_name, datetime=at or bar.datetime, open_price=bar.open_price, high_price=bar.high_price,
                   low_price=bar.low_price, close_price=bar.close_price, volume=bar.volume, turnover=bar.turnover, open_interest=bar.open_interest)


class BarGenerator:
    """minute bars from ticks; bars of x minutes (x divides 60), x hours or a day from minute bars"""

    def __init__(self, on_bar=None, window=0, on_window_bar=None, interval=Interval.MINUTE, daily_end=None, **old):
        self.on_bar, self.window, self.interval = on_bar or old.get("onBar"), int(window or old.get("xmin") or 0), interval
        self.on_window_bar = on_window_bar or old.get("onXminBar") or old.get("onWindowBar")
        self.daily_end, self.interval_count = daily_end, 0
        self.on_day_bar = old.get("onDayBar") or old.get("on_day_bar") or old.get("on_daily_bar")     # beside the window's bars, where the date changes
        self.bar = self.window_bar = self.hour_bar = self.daily_bar = self.last_bar = self.last_tick = None

    xmin, onBar, onXminBar, xminBar = _both("window"), _both("on_bar"), _both("on_window_bar"), _both("window_bar")

    def update_tick(self, tick):
        if not tick.last_price:
            return
        at = tick.datetime.replace(second=0, microsecond=0)
        if self.bar is not None and self.bar.datetime != at:
            self.on_bar(self.bar)
            self.bar = None
        if self.bar is None:
            self.bar = BarData(symbol=tick.symbol, exchange=tick.exchange, datetime=at, open_price=tick.last_price, high_price=tick.last_price, low_price=tick.last_price,
                               close_price=tick.last_price)
        else:
            self.bar.high_price, self.bar.low_price = max(self.bar.high_price, tick.last_price), min(self.bar.low_price, tick.last_price)
            self.bar.close_price = tick.last_price
        self.last_tick = tick

    def update_bar(self, bar):
        i = self.interval
        if self.on_day_bar:
            self._day(bar, self.on_day_bar)
        if i == Interval.HOUR:
            self._hours(bar)
        elif i in (Interval.DAILY, Interval.WEEKLY):
            self._day(bar, self.on_window_bar, i == Interval.WEEKLY)
        elif self.window:
            w = self.window_bar
            if w is None:
                self.window_bar = _first(bar, bar.datetime.replace(second=0, microsecond=0))
            else:
                _merged(w, bar)
            if not (bar.datetime.minute + 1) % self.window:
                done, self.window_bar = self.window_bar, None
                self.on_window_bar(done)
        self.last_bar = bar

    def _hours(self, bar):
        done, at = None, bar.datetime.replace(minute=0, second=0, microsecond=0)
        if self.hour_bar is None:
            self.hour_bar = _first(bar, at)
        elif bar.datetime.minute == 59:
            _merged(self.hour_bar, bar)
            done, self.hour_bar = self.hour_bar, None
        elif bar.datetime.hour != self.hour_bar.datetime.hour:
            done, self.hour_bar = self.hour_bar, _first(bar, at)
        else:
            _merged(self.hour_bar, bar)
        if done is not None:
            self._hour(done)

    def _hour(self, bar):
        if self.window <= 1:
            self.on_window_bar(bar)
            return
        if self.window_bar is None:
            self.window_bar = _first(bar)
        else:
            _merged(self.window_bar, bar)
        self.interval_count += 1
        if not self.interval_count % self.window:
            self.interval_count = 0
            done, self.window_bar = self.window_bar, None
            self.on_window_bar(done)

    def _day(self, bar, tell, week=False):
        """a day ends at daily_end, else where the date changes; a week where its number changes"""
        d = self.daily_bar
        if d is not None and self.daily_end is None and (bar.datetime.isocalendar()[:2] != self.last_bar.datetime.isocalendar()[:2] if week
                                                         else bar.datetime.date() != self.last_bar.datetime.date()):
            self.daily_bar = _first(bar)
            tell(d)
            return
        if d is None:
            self.daily_bar = _first(bar)
        else:
            _merged(d, bar)
        if self.daily_end is not None and (bar.datetime + dt.timedelta(minutes=1)).time().replace(second=0, microsecond=0) in (
                self.daily_end, (dt.datetime.combine(dt.date(2000, 1, 1), self.daily_end) + dt.timedelta(minutes=1)).time()):
            done, self.daily_bar = self.daily_bar, None
            tell(done)

    def generate(self):
        bar, self.bar = self.bar, None
        if bar is not None:
            self.on_bar(bar)
        return bar

    updateTick, updateBar = update_tick, update_bar


class ArrayManager:
    """the last `size` bars as arrays and TA-Lib's functions on them"""

    def __init__(self, size=100):
        self.count, self.size, self.inited = 0, size, False
        for name in ("open", "high", "low", "close", "volume", "turnover", "open_interest"):
            setattr(self, name + "_array", np.zeros(size))

    def update_bar(self, bar):
        self.count += 1
        if not self.inited and self.count >= self.size:
            self.inited = True
        for a, v in ((self.open_array, bar.open_price), (self.high_array, bar.high_price), (self.low_array, bar.low_price), (self.close_array, bar.close_price),
                     (self.volume_array, bar.volume), (self.turnover_array, bar.turnover), (self.open_interest_array, bar.open_interest)):
            a[:-1] = a[1:]
            a[-1] = v

    updateBar = update_bar
    open = openArray = property(lambda self: self.open_array)
    high = highArray = property(lambda self: self.high_array)
    low = lowArray = property(lambda self: self.low_array)
    close = closeArray = property(lambda self: self.close_array)
    volume = volumeArray = property(lambda self: self.volume_array)
    turnover = property(lambda self: self.turnover_array)
    open_interest = openInterest = property(lambda self: self.open_interest_array)

    def boll(self, n, dev, array=False):
        mid, std = self.sma(n, array=array), self.std(n, 1, array=array)
        return mid + std * dev, mid - std * dev

    def keltner(self, n, dev, array=False):
        mid, atr = self.sma(n, array=array), self.atr(n, array=array)
        return mid + atr * dev, mid - atr * dev

    def donchian(self, n, array=False):
        import talib
        up, down = talib.MAX(self.high_array, n), talib.MIN(self.low_array, n)
        return (up, down) if array else (up[-1], down[-1])


def _indicator(name: str, inputs: tuple, options: tuple):
    """am.rsi(14), am.rsi(14, array=True), am.macd(12, 26, 9)"""
    def f(self, *args, array=False, **named):
        import talib
        if len(args) > len(options):
            args, array = args[:len(options)], args[len(options)]
        given = dict(zip(options, args))
        given.update({{"n": options[0] if options else "n"}.get(k, k): v for k, v in named.items()})
        given = {k: (float(v) if k.startswith("nbdev") or k in ("acceleration", "maximum") else v if k.endswith("matype") else int(v)) for k, v in given.items()}
        out = getattr(talib, name.upper())(*(getattr(self, i + "_array") for i in inputs), **given)
        if array:
            return out
        return tuple(x[-1] for x in out) if isinstance(out, tuple) else out[-1]
    f.__name__ = name
    return f


_HLC, _N = ("high", "low", "close"), ("timeperiod",)
for _name, _in, _opt in (
        [(x, ("close",), _N) for x in ("sma", "ema", "kama", "wma", "cmo", "mom", "roc", "rocr", "rocp", "rocr_100", "trix", "rsi", "linearreg", "linearreg_slope", "dema", "tema", "trima", "midpoint")]
        + [(x, _HLC, _N) for x in ("cci", "atr", "natr", "adx", "adxr", "dx", "minus_di", "plus_di", "willr")]
        + [("std", ("close",), ("timeperiod", "nbdev")), ("apo", ("close",), ("fastperiod", "slowperiod", "matype")), ("ppo", ("close",), ("fastperiod", "slowperiod", "matype")),
           ("macd", ("close",), ("fastperiod", "slowperiod", "signalperiod")), ("obv", ("close", "volume"), ()), ("ultosc", _HLC, ("timeperiod1", "timeperiod2", "timeperiod3")),
           ("trange", _HLC, ()), ("aroon", ("high", "low"), _N), ("aroonosc", ("high", "low"), _N), ("minus_dm", ("high", "low"), _N), ("plus_dm", ("high", "low"), _N),
           ("mfi", _HLC + ("volume",), _N), ("ad", _HLC + ("volume",), ()), ("adosc", _HLC + ("volume",), ("fastperiod", "slowperiod")), ("bop", ("open",) + _HLC, ()),
           ("stoch", _HLC, ("fastk_period", "slowk_period", "slowk_matype", "slowd_period", "slowd_matype")), ("sar", ("high", "low"), ("acceleration", "maximum"))]):
    setattr(ArrayManager, _name, _indicator({"std": "stddev", "rocr_100": "rocr100"}.get(_name, _name), _in, _opt))


class CtaTemplate:
    author = ""
    parameters: list = []
    variables: list = []
    paramList: list = []
    varList: list = []
    syncList: list = []
    className = "CtaTemplate"
    productClass = currency = ""

    def __init__(self, cta_engine=None, strategy_name="", vt_symbol="", setting=None):
        if isinstance(strategy_name, dict) or strategy_name is None:         # version 1: (ctaEngine, setting)
            strategy_name, setting = "", strategy_name
        if isinstance(vt_symbol, dict):         # (engine, name, settings)
            vt_symbol, setting = "", vt_symbol
        self.cta_engine, self.strategy_name, self.vt_symbol = cta_engine, strategy_name, vt_symbol or getattr(cta_engine, "vt_symbol", "")
        self.inited = self.trading = False
        self.pos = 0
        self.variables = ["inited", "trading", "pos"] + list(self.variables)
        self.update_setting(setting or {})

    ctaEngine, vtSymbol, name = _both("cta_engine"), _both("vt_symbol"), _both("strategy_name")

    @property
    def exchange_info(self):        # of a dialect: the steps of price and volume
        return {"price_tick": self.cta_engine.pricetick, "volume_tick": 1, "exchange_name": "LOCAL"}

    @property
    def symbol(self):
        return self.__dict__.get("symbol") or str(self.vt_symbol).split(".")[0]

    @symbol.setter
    def symbol(self, value):
        self.__dict__["symbol"] = value

    def update_setting(self, setting):
        for name in list(self.parameters) + list(self.paramList):
            if name in setting:
                setattr(self, name, setting[name])

    @classmethod
    def get_class_parameters(cls):
        return {n: getattr(cls, n) for n in cls.parameters}

    def get_parameters(self):
        return {n: getattr(self, n) for n in self.parameters}

    def get_variables(self):
        return {n: getattr(self, n) for n in self.variables}

    def on_init(self):
        pass

    on_start = on_stop = onInit = onStart = onStop = on_init

    def on_tick(self, tick):
        pass

    on_bar = on_trade = on_order = on_stop_order = onTick = onBar = onTrade = onOrder = onStopOrder = on_tick

    def buy(self, *args, **named):
        return self._send(Direction.LONG, Offset.OPEN, *args, **named)

    def sell(self, *args, **named):
        return self._send(Direction.SHORT, Offset.CLOSE, *args, **named)

    def short(self, *args, **named):
        return self._send(Direction.SHORT, Offset.OPEN, *args, **named)

    def cover(self, *args, **named):
        return self._send(Direction.LONG, Offset.CLOSE, *args, **named)

    def _send(self, direction, offset, *args, **named):
        """(price, volume, stop=False, lock, net), in a dialect (pair, exchange, price, volume, stop) with a list of (number, order) for answer"""
        dialect = len(args) > 1 and isinstance(args[0], str) and not args[0].replace(".", "", 1).isdigit()
        given = dict(zip(("price", "volume", "stop", "lock", "net"), args[2:] if dialect else args))
        given.update({k: v for k, v in named.items() if k in ("price", "volume", "stop", "lock", "net")})
        names = self.send_order(direction, offset, given["price"], given["volume"], bool(given.get("stop", False)), given.get("lock", False), given.get("net", False))
        engine = self.cta_engine
        return [(n, engine.limits.get(n) or engine.stops[n]) for n in names] if dialect else names

    def send_order(self, direction, offset, price, volume, stop=False, lock=False, net=False):
        return self.cta_engine.send_order(self, direction, offset, price, volume, bool(stop)) if self.trading else []

    def sendOrder(self, kind, price, volume, stop=False):       # noqa: N802 - version 1
        return {"\u4e70\u5f00": self.buy, "\u5356\u5e73": self.sell, "\u5356\u5f00": self.short, "\u4e70\u5e73": self.cover}[kind](price, volume, stop)

    def cancel_order(self, vt_orderid):
        if self.trading:
            self.cta_engine.cancel_order(self, vt_orderid)

    def cancel_all(self):
        if self.trading:
            self.cta_engine.cancel_all(self)

    cancelOrder, cancelAll = cancel_order, cancel_all

    def write_log(self, msg, *more):
        print(msg)

    writeCtaLog = writeLog = write_important_log = write_log

    def get_engine_type(self):
        return EngineType.BACKTESTING

    def getEngineType(self):        # noqa: N802 - version 1
        return "backtesting"

    def get_pricetick(self):
        return self.cta_engine.pricetick

    def get_size(self):
        return 1

    def load_bar(self, days, interval=Interval.MINUTE, callback=None, use_database=False):
        self.cta_engine.load_bar(days, callback)
        return []

    def load_tick(self, days=1):
        return []

    loadBar, loadTick, getPriceTick = load_bar, load_tick, get_pricetick

    def put_event(self, *args):
        pass

    putEvent = put_timer_event = send_email = sync_data = saveSyncData = put_event


class CtaSignal:
    def __init__(self, *args):
        self.signal_pos = 0

    def on_tick(self, tick):
        pass

    on_bar = onTick = onBar = on_tick

    def set_signal_pos(self, pos):
        self.signal_pos = pos

    def get_signal_pos(self):
        return self.signal_pos

    signalPos, setSignalPos, getSignalPos = _both("signal_pos"), set_signal_pos, get_signal_pos


class TargetPosTemplate(CtaTemplate):
    """a strategy that names the position it wants; orders through the market bring it there"""
    tick_add = tickAdd = 1
    target_pos = 0
    last_bar = last_tick = None
    targetPos, lastBar, lastTick = _both("target_pos"), _both("last_bar"), _both("last_tick")

    def on_tick(self, tick):
        self.last_tick = tick

    def on_bar(self, bar):
        self.last_bar = bar

    onTick, onBar = on_tick, on_bar

    def set_target_pos(self, target_pos):
        self.target_pos = target_pos
        self.trade()

    def trade(self):
        self.cancel_all()
        change = self.target_pos - self.pos
        if not change or self.last_bar is None:
            return
        add = (self.tick_add if self.tick_add != 1 else self.tickAdd) * self.cta_engine.pricetick
        if change > 0:
            self.buy(self.last_bar.close_price + add, abs(change))
        else:
            self.short(self.last_bar.close_price - add, abs(change))

    setTargetPos = set_target_pos


OWN = (CtaTemplate, TargetPosTemplate)
ASKED: dict = {}        # class -> the setting a file's own backtest gives it


class BacktestingEngine:
    """a file's own backtest: it is not run, its settings are kept [OWN-SETTINGS]"""

    def __init__(self, *args, **named):
        self.daily_df = self.daily_results = Quiet("results")

    def add_strategy(self, strategy_class, setting=None, *more):
        if isinstance(strategy_class, type):
            ASKED[strategy_class.__name__] = dict(setting or {})

    initStrategy = add_strategy

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(name)


class Settings(dict):
    """a strategy's settings; what it asks for without having it is the market's name, else its own default"""

    def __init__(self, given, symbol):
        super().__init__(given)
        self.symbol = symbol

    def __missing__(self, name):
        if str(name).lower() in ("symbol", "vtsymbol", "vt_symbol", "symbol_pair"):
            return self.symbol
        raise KeyError(name)


class Main:
    """what a strategy asks the main engine: the contract and an account"""

    def __init__(self, engine):
        self.engine = engine

    def get_contract(self, *args):
        e = self.engine
        return Data(symbol=e.vt_symbol.split(".")[0], exchange=Exchange("LOCAL"), pricetick=e.pricetick, size=1, min_volume=1, name=e.vt_symbol, product=Product.FUTURES,
                    priceTick=e.pricetick, stop_supported=False, history_data=False, net_position=False)

    def get_account(self, *args):
        return Data(balance=self.engine.capital, frozen=0.0, available=self.engine.capital, accountid="1", vt_accountid="1")

    getContract, getAccount = get_contract, get_account

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(name)


class Engine:
    """[VNPY-FILLS] one strategy on one market's minute bars; orders from bar number `begin` on, before it the days load_bar asks for"""
    capital, size, rate, slippage, mode = 1_000_000, 1, 0.0, 0.0, BacktestingMode.BAR
    keeps_pos = True        # False: the strategy adds up its position itself

    def __init__(self, vt_symbol: str, pricetick: float, times, o, h, l, c, v, begin=0):
        self.main_engine = self.mainEngine = Main(self)
        self.begin, self.trades, self.priceTick = begin, {}, pricetick
        self.vt_symbol, self.pricetick = vt_symbol, pricetick
        self.engine_type, self.engineType = EngineType.BACKTESTING, "backtesting"
        self.t, self.o, self.h, self.l, self.c, self.v = times, o, h, l, c, v
        self.days, self.callback = 0, None
        self.limits, self.stops, self.n, self.i = {}, {}, 0, 0
        self.fills: list = []       # bar, signed volume, price

    def __getattr__(self, name):        # main_engine, event_engine ...: a live engine's parts
        if name.startswith("__") or name in ("strategy", "now", "told", "seen"):
            raise AttributeError(name)
        return Quiet(name)

    def load_bar(self, days, callback):
        self.days, self.callback = max(self.days, int(days)), callback

    def send_order(self, strategy, direction, offset, price, volume, stop):
        price, volume = round_to(price, self.pricetick), float(volume)
        if not volume > 0 or price != price:
            return []
        self.n += 1
        if stop:
            name = f"STOP.{self.n}"
            self.stops[name] = StopOrder(symbol=self.vt_symbol.split(".")[0], direction=direction, offset=offset, price=price, volume=volume, stop_orderid=name, datetime=self.now)
        else:
            name = f"BACKTESTING.{self.n}"
            self.limits[name] = OrderData(symbol=self.vt_symbol.split(".")[0], direction=direction, offset=offset, price=price, volume=volume, orderid=str(self.n), vt_orderid=name,
                                          datetime=self.now)
        return Names([name])

    def cancel_order(self, strategy, vt_orderid):
        for name in vt_orderid if isinstance(vt_orderid, (list, tuple)) else [vt_orderid]:
            order = self.limits.pop(name, None)
            if order is not None:
                order.status = Status.CANCELLED
                self.told["order"](order)
            order = self.stops.pop(name, None)
            if order is not None:
                order.status = StopOrderStatus.CANCELLED
                self.told["stop_order"](order)

    def sendOrder(self, vt_symbol, kind, price, volume, strategy, *more):        # noqa: N802 - version 1
        return strategy.sendOrder(kind, price, volume)

    def sendStopOrder(self, vt_symbol, kind, price, volume, strategy, *more):    # noqa: N802
        return strategy.sendOrder(kind, price, volume, True)

    def cancelOrder(self, vt_orderid, *more):       # noqa: N802
        self.cancel_order(None, vt_orderid)

    cancelStopOrder = cancelOrder

    def cancel_all(self, strategy):
        for name in list(self.limits) + list(self.stops):
            self.cancel_order(strategy, name)

    def _trade(self, strategy, order, price):
        self.n += 1
        sign = 1 if order.direction == Direction.LONG else -1
        trade = TradeData(symbol=order.symbol, direction=order.direction, offset=order.offset, price=price, volume=order.volume, orderid=str(self.n), tradeid=str(self.n),
                          vt_orderid=getattr(order, "vt_orderid", "") or f"BACKTESTING.{self.n}", vt_tradeid=f"BACKTESTING.{self.n}", datetime=self.now)
        if self.keeps_pos:
            strategy.pos += sign * order.volume
            if strategy.pos == int(strategy.pos):
                strategy.pos = int(strategy.pos)
        self.fills.append((self.i, sign * order.volume, price))
        self.trades[trade.vt_tradeid] = trade
        self.told["trade"](trade)

    def _cross(self, strategy):
        i = self.i
        o, h, l = self.o[i], self.h[i], self.l[i]
        for name, order in list(self.limits.items()):
            long = order.direction == Direction.LONG
            if name in self.limits and (order.price >= l if long else order.price <= h):
                del self.limits[name]
                order.traded, order.status = order.volume, Status.ALLTRADED
                self.told["order"](order)
                self._trade(strategy, order, min(order.price, o) if long else max(order.price, o))
        for name, order in list(self.stops.items()):
            long = order.direction == Direction.LONG
            if name in self.stops and (order.price <= h if long else order.price >= l):
                del self.stops[name]
                order.status = StopOrderStatus.TRIGGERED
                self.told["stop_order"](order)
                self._trade(strategy, order, max(order.price, o) if long else min(order.price, o))

    def _bar(self, i):
        return BarData(symbol=self.vt_symbol.split(".")[0], datetime=self.t[i], open_price=self.o[i], high_price=self.h[i], low_price=self.l[i], close_price=self.c[i], volume=self.v[i],
                       interval=Interval.MINUTE)

    def run(self, cls, setting: dict, stop_at=lambda: False) -> None:
        import inspect
        base = next(b for b in cls.__mro__ if b in OWN)
        old = lambda name, camel: any(camel in k.__dict__ for k in cls.__mro__[:cls.__mro__.index(base)]) and not any(      # noqa: E731
            name in k.__dict__ for k in cls.__mro__[:cls.__mro__.index(base)])
        self.now, self.told = self.t[0], dict.fromkeys(("order", "stop_order", "trade"), lambda x: None)
        most = len([p for p in inspect.signature(cls.__init__).parameters.values() if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]) - 1
        given = Settings(setting, self.vt_symbol)
        s = cls(self, given) if most <= 2 else cls(self, cls.__name__, given) if most == 3 else cls(self, cls.__name__, self.vt_symbol, given)
        for name in setting:
            if hasattr(s, name):
                setattr(s, name, setting[name])
        call = {n: getattr(s, camel if old(n, camel) else n) for n, camel in (("on_init", "onInit"), ("on_start", "onStart"), ("on_stop", "onStop"), ("on_bar", "onBar"), ("on_order", "onOrder"),
                                                                              ("on_trade", "onTrade"), ("on_stop_order", "onStopOrder"))}
        self.told = {"order": call["on_order"], "trade": call["on_trade"], "stop_order": call["on_stop_order"]}
        self.strategy = s
        call["on_init"]()
        feed, n = self.callback or call["on_bar"], len(self.t)
        i = bisect.bisect_left(self.t, self.t[min(self.begin, n - 1)] - dt.timedelta(days=self.days)) if self.days else self.begin
        while i < min(self.begin, n):
            self.i, self.now = i, self.t[i]
            feed(self._bar(i))
            i += 1
        s.inited = True
        call["on_start"]()
        s.trading = True
        on_bar = call["on_bar"]
        while i < n:
            self.i, self.now = i, self.t[i]
            if self.limits or self.stops:
                self._cross(s)
            on_bar(self._bar(i))
            i += 1
            if not i % 50 and stop_at():
                break
        self.seen = i
        call["on_stop"]()


class Names(list):
    """version 1 kept the one order's name where later versions return a list"""

    def __hash__(self):
        return hash(tuple(self))


CONSTANTS = {"EMPTY_STRING": "", "EMPTY_UNICODE": "", "EMPTY_INT": 0, "EMPTY_FLOAT": 0.0, "DIRECTION_LONG": Direction.LONG, "DIRECTION_SHORT": Direction.SHORT, "DIRECTION_NET": Direction.NET,
             "OFFSET_OPEN": Offset.OPEN, "OFFSET_CLOSE": Offset.CLOSE, "OFFSET_CLOSETODAY": Offset.CLOSETODAY, "OFFSET_CLOSEYESTERDAY": Offset.CLOSEYESTERDAY, "OFFSET_NONE": Offset.NONE,
             "STATUS_NOTTRADED": Status.NOTTRADED, "STATUS_PARTTRADED": Status.PARTTRADED, "STATUS_ALLTRADED": Status.ALLTRADED, "STATUS_CANCELLED": Status.CANCELLED,
             "STATUS_REJECTED": Status.REJECTED, "CTAORDER_BUY": "\u4e70\u5f00", "CTAORDER_SELL": "\u5356\u5e73", "CTAORDER_SHORT": "\u5356\u5f00", "CTAORDER_COVER": "\u4e70\u5e73",
             "STOPORDERPREFIX": "STOP", "STOPORDER_PREFIX": "STOP", "STOPORDER_WAITING": StopOrderStatus.WAITING, "STOPORDER_CANCELLED": StopOrderStatus.CANCELLED,
             "STOPORDER_TRIGGERED": StopOrderStatus.TRIGGERED, "ENGINETYPE_BACKTESTING": "backtesting", "ENGINETYPE_TRADING": "trading",
             "TICK_DB_NAME": "", "MINUTE_DB_NAME": "", "DAILY_DB_NAME": "", "INTERVAL_1M": "1m"}
NAMES = dict(CONSTANTS, CtaTemplate=CtaTemplate, CtaSignal=CtaSignal, TargetPosTemplate=TargetPosTemplate, BarGenerator=BarGenerator, ArrayManager=ArrayManager, BarManager=BarGenerator,
             StopOrder=StopOrder, TickData=TickData, BarData=BarData, TradeData=TradeData, OrderData=OrderData, VtBarData=BarData, VtTickData=TickData, VtOrderData=OrderData,
             VtTradeData=TradeData, ContractData=Data, VtContractData=Data, AccountData=Data, VtAccountData=Data, PositionData=Data, VtPositionData=Data, SubscribeRequest=Data,
             OrderRequest=Data, CancelRequest=Data, HistoryRequest=Data, VtOrderReq=Data, VtCancelOrderReq=Data, VtSubscribeReq=Data, CtaBarData=BarData, CtaTickData=TickData, Direction=Direction, Offset=Offset, Status=Status, OrderType=OrderType, Interval=Interval, Exchange=Exchange,
             Product=Product, EngineType=EngineType, StopOrderStatus=StopOrderStatus, BacktestingMode=BacktestingMode, BacktestingEngine=BacktestingEngine, round_to=round_to,
             floor_to=floor_to, ceil_to=ceil_to, SETTINGS={}, get_round_order_price=round_to, get_vt_key=lambda *a: ".".join(map(str, a)), MAX_PRICE_NUM=5, MIN_FLOAT_VAL=1e-9,
             get_two_currency=lambda pair: tuple(str(pair).replace("/", "_").split("_")[:2]))
PATHS = """vnpy vnpy_ctastrategy vnpy_ctastrategy.template vnpy_ctastrategy.base vnpy_ctastrategy.backtesting vnpy_ctastrategy.engine vnpy_ctabacktester vnpy_sqlite vnpy_ctp vnpy_ctptest vnpy_datamanager
 vnpy_rqdata vnpy_mysql vnpy_mongodb vnpy_portfoliostrategy vnpy_portfoliostrategy.utility vnpy_spreadtrading vnpy_scripttrader vnpy_chartwizard vnpy_riskmanager vnpy_binance vnpy_okex vnpy_paperaccount
 vnpy.app vnpy.app.cta_strategy vnpy.app.cta_strategy.template vnpy.app.cta_strategy.base vnpy.app.cta_strategy.backtesting vnpy.app.cta_strategy.engine vnpy.app.cta_strategy.strategies
 vnpy.app.cta_backtester vnpy.app.portfolio_strategy vnpy.app.script_trader vnpy.app.spread_trading vnpy.app.data_manager vnpy.app.algo_trading vnpy.app.risk_manager
 vnpy.trader vnpy.trader.constant vnpy.trader.object vnpy.trader.utility vnpy.trader.setting vnpy.trader.database vnpy.trader.engine vnpy.trader.event vnpy.trader.app vnpy.trader.ui vnpy.trader.ui.qt
 vnpy.trader.optimize vnpy.trader.datafeed vnpy.trader.gateway vnpy.trader.converter vnpy.trader.mddata vnpy.trader.rqdata vnpy.trader.logger vnpy.event vnpy.event.engine vnpy.event.eventEngine
 vnpy.trader.vtConstant vnpy.trader.vtObject vnpy.trader.vtUtility vnpy.trader.vtGateway vnpy.trader.vtFunction vnpy.trader.vtGlobal vnpy.trader.vtEvent vnpy.trader.vtEngine
 vnpy.trader.app.ctaStrategy vnpy.trader.app.ctaStrategy.ctaTemplate vnpy.trader.app.ctaStrategy.ctaBase vnpy.trader.app.ctaStrategy.ctaBacktesting vnpy.trader.app.ctaStrategy.ctaEngine
 vnpy.trader.app.ctaStrategy.strategy vnpy.trader.language vnpy.trader.language.chinese vnpy.trader.language.chinese.constant vnpy.gateway vnpy.api vnpy.chart
 ctaTemplate ctaBase ctaBacktesting ctaEngine vtConstant vtObject vtFunction vtUtility vtGateway eventEngine""".split()
ALONE = {p for p in PATHS if "." not in p} - {"vnpy", "eventEngine"}
STAR = list(NAMES)
MARKS = {"get_round_order_price", "CtaTemplate", "TargetPosTemplate", "CtaSignal", "BarGenerator", "ArrayManager"}


def forks(texts, folder, package="") -> list:
    """[FORKS] the import paths under which copies of vn.py give the same names: a known path behind another package
    (cyvn.trader.vtObject), and any module that gives one of MARKS unless the repository has it and it defines none of them"""
    out = {}
    for text in texts:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for n in ast.walk(tree):
            if not isinstance(n, ast.ImportFrom) or n.level and not package:
                continue
            name = n.module or ""
            if n.level:
                own = package.split(".")
                name = ".".join(own[:len(own) - n.level + 1] + ([name] if name else []))
            if name in PATHS or name in out or name.split(".")[0] in ("quantrolean_shims", "talib"):
                continue
            tail = "." in name and name.rpartition(".")[2] in ALONE or "." in name and any(("." + name).endswith("." + p.split(".", 1)[1]) or p.endswith("." + name) for p in PATHS if p.count(".") > 1)
            if tail or MARKS & {a.name for a in n.names} and not _own_module(folder, name, package):
                out[name] = None
    return list(out)


def _own_module(folder, name, package) -> bool:
    """the repository keeps this module and it defines none of MARKS itself"""
    if not folder:
        return False
    parts, own = name.split("."), package.split(".") if package else []
    if own and parts[0] == own[0]:
        same = next((i for i, (a, b) in enumerate(zip(parts, own)) if a != b), min(len(parts), len(own)))
        up = len(own) - same
        parts = ([f"_ql_up{up}"] if up else []) + parts[same:]
    for end in (".py", os.sep + "__init__.py"):
        path = os.path.join(folder, *parts) + end
        if os.path.isfile(path):
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                return not re.search(r"^(?:class|def)\s+(" + "|".join(sorted(MARKS)) + r")\b", f.read(), re.M)
    return False


def modules(more=(), folder=None) -> dict:
    """every path as a module; what a repository keeps beside them (vnpy.trader.app.ctaStrategy.ctaLineBar) is found in folder"""
    out = {}
    for name in PATHS + list(more):
        head = name.split(".")
        for i in range(1, len(head) + 1):
            part, last = ".".join(head[:i]), i == len(head)
            if part in out and not last or not last and part in sys.modules and part not in PATHS:
                continue
            m = out[part] = out.get(part) or module(part)
            m.__path__ = [p for p in [os.path.join(folder, *head[:i])] if os.path.isdir(p)] if folder else []
            if last:
                vars(m).update(NAMES)
                if head[-1] in ("ctaBase", "vtObject", "ctaTemplate"):       # their `import *` brings this along
                    m.datetime = dt.datetime
                m.__all__ = STAR
            if i > 1:
                up = ".".join(head[:i - 1])
                setattr(out[up] if up in out else sys.modules[up], head[i - 1], m)
    return out
