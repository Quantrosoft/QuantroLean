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
"""blankly_names.py: the words of blankly, a package for bots that are called with the price at every candle

A program makes an exchange and a Strategy on it, hands over its functions (add_price_event, add_bar_event, add_arbitrage_event) with a symbol
and a resolution, and calls backtest() or start(). Written from the package's public guide and from what the programs do with its words.
- [FIRST-CALL] backtest() and start() only end the setting up: the run begins when the file is through, over the bars of the runner.
- [HISTORY] interface.history() gives the candles that are over at the moment of the call; init() is called at the first moment, after a
  stretch of bars it can look back on.
- [SHORT] Coins of a spot exchange cannot be sold short; shares, currencies and futures can. An order the money does not pay for raises
  InvalidOrder.
- [CLOSE-IT] blankly.futures.utils.close_position(symbol, state) sends the open position of the symbol back to the market; without one it does
  nothing. Programs call it in init(), as teardown and when their signal is gone.
- The indicators are those of tulipy: they give only the values they have."""
from __future__ import annotations

import collections
import decimal
import types

import numpy as np
import pandas as pd

from quantrolean_shims import indicator_packages as tulip
from quantrolean_shims.bars import QUOTES, tf_seconds

SPOT = ("CoinbasePro", "Coinbase", "Binance", "Kucoin", "Okx", "KeylessExchange")
OTHERS = ("Alpaca", "Oanda", "FTX", "FTXFutures", "BinanceFutures", "MetaApi", "PaperTrade", "KeylessFuturesExchange", "Dydx")
COLUMNS = ("time", "low", "high", "open", "close", "volume")


class InvalidOrder(Exception):
    """an order the exchange does not take"""


class Named(dict):
    """a dictionary whose keys are attributes too"""
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    __setattr__ = dict.__setitem__


def seconds_of(resolution) -> int:
    if isinstance(resolution, (int, float)):
        return max(int(resolution), 60)
    text = str(resolution).strip()
    if text.isdigit():
        return max(int(text), 60)
    return max(int(text[:-1] or 1) * 31557600 if text[-1:] in "yY" else tf_seconds(text), 60)


def trunc(number, decimals: int) -> float:
    """cut off, never rounded"""
    step = 10.0 ** int(decimals)
    return int(float(number) * step + (1e-9 if number > 0 else -1e-9)) / step


def count_decimals(number) -> int:
    return max(-decimal.Decimal(str(number)).normalize().as_tuple().exponent, 0)


class Sent:
    """an order as the program sees it"""
    def __init__(self, o):
        self._o = o

    def get_id(self):
        return self._o.number

    get_order_id = get_id

    def __getitem__(self, key):
        return self.get_status(True).get(key)

    def get_status(self, full=False):
        o = self._o
        word = {"waiting": "open", "filled": "done", "cancelled": "canceled", "refused": "rejected"}[o.status]
        return {"id": o.number, "status": word, "symbol": o.name, "size": abs(o.units), "side": "buy" if o.units > 0 else "sell", "price": o.price or o.filled} if full else word

    def __getattr__(self, name):
        if name.startswith("get_"):
            return lambda: self.get_status(True).get(name[4:])
        got = self.get_status(True) if not name.startswith("__") else {}
        if name in got:
            return got[name]
        raise AttributeError(name)


class Account:
    """interface.account: by the name of the symbol or of its base"""
    def __init__(self, interface):
        self._i = interface

    def __getitem__(self, asset):
        i = self._i
        if str(asset).upper() in ("USD", "USDT", "USDC", "EUR", "BUSD"):
            return Named(available=i.cash, hold=0.0)
        return Named(available=i.platform.book.units.get(i.platform.market_of(asset), 0.0), hold=0.0)

    __getattr__ = lambda self, name: self[name] if not name.startswith("_") else object.__getattribute__(self, name)  # noqa: E731

    def __contains__(self, asset):
        return True

    def get(self, asset, usual=None):
        return self[asset]

    def keys(self):
        return ["USD", *self._i.platform.book.names.values()]

    def __iter__(self):
        return iter(self.keys())

    def items(self):
        return [(k, self[k]) for k in self.keys()]


class Interface:
    def __init__(self, platform, kind):
        self.platform, self.kind, self.account = platform, kind, Account(self)

    cash = property(lambda self: self.platform.book.cash)

    def _market(self, symbol):
        m = self.platform.market_of(symbol)
        if m is None:
            raise InvalidOrder(f"no market {symbol}")
        return m

    def _send(self, symbol, side, size, *more):
        side = str(getattr(side, "value", side)).lower()
        if side not in ("buy", "sell"):
            raise InvalidOrder(f"side {side}")
        if not size or not float(size) > 0:
            raise InvalidOrder("a size of nothing")
        o = self.platform.book.send(symbol, self._market(symbol), float(size) * (1 if side == "buy" else -1), *more)
        self.platform.asked[o.kind] += 1
        if o.status == "refused":
            raise InvalidOrder(o.why)
        return Sent(o)

    def market_order(self, symbol, side, size, *_, **__):
        return self._send(symbol, side, size)

    def limit_order(self, symbol, side, price, size, *_, **__):
        return self._send(symbol, side, size, "limit", price)

    def _leave(self, symbol, price, size, *_, **__):
        have = self.platform.book.units.get(self._market(symbol), 0.0)
        return self._send(symbol, "buy" if have < 0 else "sell", size, "touch", price)

    take_profit_order = stop_loss_order = take_profit = stop_loss = _leave

    def cancel_order(self, symbol, order_id=None, **_):
        o = self.platform.book.orders.get(getattr(order_id, "get_id", lambda: order_id)())
        if o is not None:
            self.platform.book.cancel(o)
        return {"order_id": order_id}

    def get_open_orders(self, symbol=None):
        return [Sent(o) for o in self.platform.book.waiting if symbol is None or o.name == symbol]

    def get_order(self, symbol, order_id):
        return Sent(self.platform.book.orders[order_id])

    def get_account(self, symbol=None):
        return self.account if symbol is None else self.account[symbol]

    def get_position(self, symbol=None):
        units = self.platform.book.units.get(self._market(symbol), 0.0) if symbol else 0.0
        return Named(symbol=symbol, size=units, side="long" if units > 0 else "short") if units else None

    def get_price(self, symbol):
        return self.platform.book.last(self._market(symbol))

    def get_fees(self, *_):
        return {"maker_fee_rate": 0.0, "taker_fee_rate": 0.0}

    def get_products(self, *_):
        return [self._product(s) for s in self.platform.symbols]

    @staticmethod
    def _product(symbol):
        base, quote = halves(symbol)
        return Named(symbol=symbol, base_asset=base, quote_asset=quote, base_min_size=1e-8, base_max_size=1e9, base_increment=1e-8)

    def get_order_filter(self, symbol):
        base, quote = halves(symbol)
        size = {"base_min_size": 1e-8, "base_max_size": 1e9, "base_increment": 1e-8, "price_increment": 1e-5, "min_price": 1e-8, "max_price": 1e9}
        funds = {k: {"min_funds": 0.01, "max_funds": 1e9, "base_min_size": 1e-8, "base_max_size": 1e9, "sizing_increment": 1e-8, "base_increment": 1e-8, "quote_increment": 0.01} for k in ("buy", "sell")}
        return {"symbol": symbol, "base_asset": base, "quote_asset": quote, "max_orders": 1e9, "limit_order": size, "market_order": size | funds, "exchange_specific": {}}

    def get_exchange_type(self):
        return self.kind.lower().replace("coinbasepro", "coinbase_pro")

    def history(self, symbol, to=200, resolution="1d", start_date=None, end_date=None, return_as="df"):
        """[HISTORY]"""
        s = seconds_of(resolution)
        x, now = self.platform.feeds(self._market(symbol)).candles(s), self.platform.book.now
        z = x.closed(now)
        n = int(to) if isinstance(to, (int, float)) else seconds_of(to) // s
        a = max(z - n, 0)
        if start_date is not None:
            a = int(np.searchsorted(x.t, _stamp(start_date), "left"))
        if end_date is not None:
            z = min(z, int(np.searchsorted(x.t, _stamp(end_date), "right")))
        got = {"time": x.t[a:z], **{k: getattr(x, k[0])[a:z] for k in COLUMNS[1:]}}
        if return_as == "df":
            return pd.DataFrame({k: v.copy() for k, v in got.items()})
        return {k: (collections.deque(v.tolist(), maxlen=max(n, 1)) if return_as == "deque" else v.tolist()) for k, v in got.items()}

    def get_product_history(self, symbol, epoch_start, epoch_stop, resolution):
        return self.history(symbol, resolution=resolution, start_date=epoch_start, end_date=epoch_stop)

    def __getattr__(self, name):
        if name.startswith("set_"):
            return lambda *a, **k: {}
        raise AttributeError(name)


def _stamp(moment) -> int:
    return int(moment if isinstance(moment, (int, float)) else pd.Timestamp(moment).timestamp())


def close_position(symbol, state) -> None:
    """[CLOSE-IT]"""
    have = state.interface.get_position(symbol)
    if have:
        state.interface.market_order(symbol, "sell" if have["size"] > 0 else "buy", abs(have["size"]))


def halves(symbol: str) -> tuple:
    up = str(symbol).replace("/", "-").replace("_", "-")
    if "-" in up:
        return tuple(up.split("-")[:2])
    return next(((up[:-len(q)], q) for q in QUOTES if up.endswith(q) and len(up) > len(q) + 2), (up, "USD"))


class Platform:
    """the package blankly of a run"""
    def __init__(self, book, feeds, market_of):
        self.book, self.feeds, self.market_of = book, feeds, market_of
        self.plans, self.symbols, self.asked, self.kinds = [], [], collections.Counter(), []

    def exchange(platform, kind):  # noqa: N805
        class Exchange:
            def __init__(self, *args, **kwargs):
                platform.kinds.append(kind)
                platform.book.short = platform.book.credit = kind not in SPOT
                self.interface = Interface(platform, kind)

            def get_interface(self):
                return self.interface

            def get_type(self):
                return self.interface.get_exchange_type()

            def __getattr__(self, name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return lambda *a, **k: None
        Exchange.__name__ = Exchange.__qualname__ = kind
        return Exchange

    def strategy(platform, name):  # noqa: N805
        class Strategy:
            def __init__(self, exchange=None, *_, **__):
                self.exchange = exchange or platform.exchange("Alpaca")()
                self.interface = self.exchange.interface

            def _add(self, kind, callback, symbol, resolution, init=None, teardown=None, variables=None, **_):
                symbols = list(symbol) if isinstance(symbol, (list, tuple, set)) else [symbol]
                platform.symbols += [s for s in symbols if s not in platform.symbols]
                base, quote = halves(symbols[0])
                s = seconds_of(resolution)
                state = types.SimpleNamespace(interface=self.interface, variables=Named(variables or {}), resolution=s, symbol=symbol, base_asset=base, quote_asset=quote, strategy=self,
                                              time=0.0, globals=Named(), blankly_globals=Named())
                if kind == "arbitrage":
                    platform.plans.append((kind, callback, symbols, s, init, state))
                else:
                    platform.plans += [(kind, callback, x, s, init, state) for x in symbols]

            def add_price_event(self, callback, symbol, resolution="1d", init=None, **more):
                self._add("price", callback, symbol, resolution, init, **more)

            def add_bar_event(self, callback, symbol, resolution="1d", init=None, **more):
                self._add("bar", callback, symbol, resolution, init, **more)

            def add_arbitrage_event(self, callback, symbols, resolution="1d", init=None, **more):
                self._add("arbitrage", callback, symbols, resolution, init, **more)

            def start(self, *_, **__):
                """[FIRST-CALL]"""

            def backtest(self, *_, **__):
                return Result()

            def __getattr__(self, name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return lambda *a, **k: None
        Strategy.__name__ = Strategy.__qualname__ = name
        return Strategy

    def modules(self) -> dict:
        whole = types.ModuleType("blankly")
        whole.__path__ = []
        parts = {k: types.ModuleType("blankly." + k) for k in ("indicators", "utils", "exchanges", "frameworks", "enums", "data", "metrics", "futures", "futures.utils", "exchanges.interfaces")}
        for k, v in vars(Indicators).items():
            if not k.startswith("_"):
                setattr(parts["indicators"], k, getattr(Indicators, k))
        parts["utils"].__dict__.update(trunc=trunc, count_decimals=count_decimals, increment_to_precision=count_decimals, time_interval_to_seconds=seconds_of, get_base_asset=lambda s: halves(s)[0],
                                       get_quote_asset=lambda s: halves(s)[1], AttributeDict=Named, info_print=lambda *a, **k: None, format_with_new_line=lambda text, *a: str(text) + " ".join(map(str, a)))
        parts["utils"].utils = parts["utils"]
        side = types.SimpleNamespace(BUY="buy", SELL="sell")
        whole.__dict__.update({k: self.exchange(k) for k in SPOT + OTHERS}, EXCHANGE_CLASS=self.exchange("CoinbasePro"), trunc=trunc, Side=side, OrderType=types.SimpleNamespace(MARKET="market", LIMIT="limit"),
                              PositionMode=types.SimpleNamespace(ONEWAY="oneway", HEDGE="hedge", BOTH="both", LONG="long", SHORT="short"), MarginType=types.SimpleNamespace(CROSSED="crossed", ISOLATED="isolated"),
                              Strategy=self.strategy("Strategy"), FuturesStrategy=self.strategy("FuturesStrategy"), is_deployed=False, time_builder=types.SimpleNamespace(time_interval_to_seconds=seconds_of),
                              PriceReader=lambda *a, **k: None, reporter=Quiet(), Screener=Quiet, Interface=Interface, StrategyState=types.SimpleNamespace, FuturesStrategyState=types.SimpleNamespace,
                              ScreenerState=types.SimpleNamespace, StrategyLogger=Quiet, InvalidOrder=InvalidOrder)
        parts["enums"].__dict__.update({k: getattr(whole, k) for k in ("Side", "OrderType", "PositionMode", "MarginType")})
        parts["frameworks"].Strategy = whole.Strategy
        parts["metrics"].cum_returns = lambda start, end: (end - start) / start
        parts["metrics"].cagr = lambda start, end, years: (end / start) ** (1 / years) - 1
        parts["futures"].__dict__.update({k: getattr(whole, k) for k in OTHERS}, FuturesStrategy=whole.FuturesStrategy, FuturesStrategyState=types.SimpleNamespace)
        parts["futures.utils"].close_position = close_position
        parts["futures"].utils = parts["futures.utils"]
        out = {"blankly": whole}
        for k, m in parts.items():
            m.__path__ = []
            out["blankly." + k] = m
            if "." not in k:
                setattr(whole, k, m)
        return out


class Quiet:
    """takes everything, says nothing"""
    def __init__(self, *_, **__):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class Result(Quiet):
    """what backtest() returns: the run is still to come"""
    def __str__(self):
        return ""

    def get_account_history(self):
        return pd.DataFrame({"time": [], "Account Value (USD)": []})

    get_returns = get_account_history

    def get_metrics(self):
        return collections.defaultdict(float)

    def to_dict(self):
        return {}


def _close(data) -> np.ndarray:
    if isinstance(data, dict):
        data = data["close"]
    return np.asarray(data["close"] if isinstance(data, pd.DataFrame) else data, dtype=float)


def _given(fn, *args):
    """an indicator without enough values gives none"""
    try:
        return fn(*args)
    except (ValueError, IndexError):
        return np.empty(0)


class Indicators:
    @staticmethod
    def rsi(data, period=14, round_rsi=False, use_series=False):
        v = _given(tulip.rsi, _close(data), period)
        return np.round(v, 2) if round_rsi else v

    @staticmethod
    def macd(data, short_period=12, long_period=26, signal_period=9):
        got = _given(tulip.macd, _close(data), short_period, long_period, signal_period)
        return got if len(got) == 3 else (np.empty(0),) * 3

    @staticmethod
    def bbands(data, period=14, stddev=2):
        got = _given(tulip.bbands, _close(data), period, stddev)
        return got if len(got) == 3 else (np.empty(0),) * 3

    bollinger_bands = bbands

    @staticmethod
    def stoch_rsi(data, rsi_period=14, stoch_period=14, k_period=3, d_period=3):
        r = _given(tulip.rsi, _close(data), rsi_period)
        k = _given(tulip.sma, _given(tulip.stochrsi, _close(data), stoch_period), k_period)
        return r, k, _given(tulip.sma, k, d_period)

    @staticmethod
    def stochastic_oscillator(high_data, low_data, close_data, pct_k_period=14, pct_k_slowing_period=3, pct_d=3, use_series=False):
        return tulip.stoch(*(np.asarray(v, float) for v in (high_data, low_data, close_data)), pct_k_period, pct_k_slowing_period, pct_d)

    @staticmethod
    def atr(high_data, low_data, close_data, period=50, use_series=False):
        return _given(tulip.atr, *(np.asarray(v, float) for v in (high_data, low_data, close_data)), period)


def _plain(name, usual):
    return staticmethod(lambda data, period=usual, use_series=False: _given(getattr(tulip, name), _close(data), period))


for _name in ("sma", "ema", "wma", "kama", "roc", "mom", "linreg"):
    setattr(Indicators, _name, _plain(_name, 50 if _name.endswith("ma") else 14))
Indicators.moving_average_convergence_divergence = Indicators.macd
