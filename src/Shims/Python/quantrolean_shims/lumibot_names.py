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
"""Lumibot's Strategy, orders, positions and backtest call without Lumibot.

Written after Lumibot's public documentation, for run_lumibot.py, which sets MARKET (market_of, bars, the main market).

[AT-THE-OPEN] An iteration at a moment sees the bars that ended before it and, as the last price, the open of the bar that
begins there. A market order sent in it fills at that price; limit, stop, trailing and bracket orders are looked at on the
bars that follow, until they fill or are cancelled ("gtc"; a "day" order until its day ends). Where a bar reaches both the
stop and the target of a position, the stop counts."""
from __future__ import annotations

import datetime as dt
import inspect
import types
import zoneinfo

import numpy as np
import pandas as pd

from quantrolean_shims.quiet import Quiet, module

NY = zoneinfo.ZoneInfo("America/New_York")
MARKET = types.SimpleNamespace(main="US500", start=0, end=0, market_of=None, bars=None, stop=lambda: False)
RUNS: list = []
MAX_RUNS = [4]
UNITS = {"minute": 60, "min": 60, "m": 60, "t": 60, "hour": 3600, "h": 3600, "day": 86400, "d": 86400, "week": 604800, "w": 604800, "month": 2592000, "second": 1, "s": 1}


def seconds_of(step, default=60) -> int:
    """'15 minutes', '1D', '5min', 'hour', 5 (minutes)"""
    if isinstance(step, (int, float)):
        return int(step * 60)
    text = str(step).strip().lower()
    digits = "".join(c for c in text if c.isdigit())
    unit = text.replace(digits, "", 1).strip()
    unit = UNITS.get(unit) or UNITS.get(unit.rstrip("s"))
    return int(digits or 1) * unit if unit else default


class _Words:
    """a class of names that are their own lower-case words"""


def words(name, **values):
    return type(name, (_Words,), values)


class Indicators:
    """strategy.indicators.rsi(asset, length=14, timestep="day"): pandas_ta's function of that name on the asset's bars, its last value"""

    def __init__(self, strategy):
        self.strategy = strategy

    def __getattr__(self, name):
        import pandas_ta
        call = getattr(pandas_ta, name)     # an AttributeError names what is not there

        def value(asset, length=14, timestep="day", **options):
            bars = self.strategy.get_historical_prices(asset, 5 * int(length) + 50, timestep)
            if bars is None or len(bars.df) < length:
                return None
            needs = inspect.signature(call).parameters
            out = call(*(bars.df[k] for k in ("high", "low", "close", "volume") if k in needs), length=int(length), **options)
            last = None if out is None else out.iloc[-1]
            return last if last is None or isinstance(last, pd.Series) else float(last)
        return value


AssetType = words("AssetType", PREDICTION_CONTRACT="prediction_contract", STOCK="stock", OPTION="option", FUTURE="future", CONT_FUTURE="cont_future", FOREX="forex", CRYPTO="crypto", INDEX="index", CRYPTO_FUTURE="crypto_future",
                  MULTILEG="multileg")


class Asset:
    AssetType = AssetType
    OptionRight = words("OptionRight", CALL="CALL", PUT="PUT")

    def __init__(self, symbol=None, asset_type="stock", expiration=None, strike=0.0, right=None, multiplier=1, leverage=1, precision=None, underlying_asset=None, auto_expiry=None, **more):
        if isinstance(symbol, Asset):
            symbol, asset_type = symbol.symbol, symbol.asset_type
        self.symbol, self.asset_type, self.expiration, self.strike, self.right = symbol, str(asset_type), expiration, strike, right
        self.multiplier, self.leverage, self.precision, self.underlying_asset, self.name = multiplier, leverage, precision, underlying_asset, symbol

    def _key(self):
        return self.symbol, self.asset_type if self.asset_type not in ("cont_future",) else "future", self.expiration, self.strike, self.right

    def __eq__(self, other):
        return isinstance(other, Asset) and self._key() == other._key() or isinstance(other, str) and self.symbol == other

    def __hash__(self):
        return hash(self.symbol)

    def __repr__(self):
        return str(self.symbol)

    @classmethod
    def symbol2asset(cls, symbol):
        return cls(symbol)


CASH = ("USD", "USDT", "USDC", "BUSD", "EUR")


def as_asset(x) -> Asset:
    if isinstance(x, tuple):
        return as_asset(x[0])
    return x if isinstance(x, Asset) else Asset(str(x))


class Bars:
    """history: .df with open high low close volume, the times in New York"""

    def __init__(self, df, asset=None, *more, **named):
        self.df, self.asset, self.symbol = df, asset, getattr(asset, "symbol", asset)

    pandas_df = property(lambda self: self.df)
    empty = property(lambda self: not len(self.df))

    def __len__(self):
        return len(self.df)

    def get_last_price(self):
        return float(self.df["close"].to_numpy()[-1])

    def get_momentum(self, num_periods=1, start=None, end=None):
        c = self.df["close"]
        if start is not None or end is not None:        # the change between two moments
            zone = lambda at: at if at is None or pd.Timestamp(at).tzinfo else pd.Timestamp(at).tz_localize(c.index.tz)     # noqa: E731
            c = c.loc[zone(start):zone(end)]
            return float(c.iloc[-1] / c.iloc[0] - 1) if len(c) else 0.0
        return float(c.iloc[-1] / c.iloc[-1 - num_periods] - 1)

    def get_last_dividend(self):
        return 0.0

    def get_total_volume(self, start=None, end=None):
        return float(self.df["volume"].iloc[start:end].sum())

    def aggregate_bars(self, frequency, **named):
        g = self.df.resample(frequency)
        out = g.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
        return Bars(out, self.asset)


class Quote:
    def __init__(self, asset, price):
        self.asset, self.price, self.bid, self.ask, self.mid_price, self.last = asset, price, price, price, price, price
        self.bid_size = self.ask_size = self.volume = 0


class TradingFee:
    def __init__(self, flat_fee=0.0, percent_fee=0.0, maker=True, taker=True, per_contract_fee=0.0):
        self.flat_fee, self.percent_fee, self.per_contract_fee = float(flat_fee), float(percent_fee), float(per_contract_fee or 0.0)


OrderSide = words("OrderSide", BUY="buy", SELL="sell", BUY_TO_COVER="buy_to_cover", SELL_SHORT="sell_short", BUY_TO_OPEN="buy_to_open", BUY_TO_CLOSE="buy_to_close", SELL_TO_OPEN="sell_to_open",
                  SELL_TO_CLOSE="sell_to_close")
OrderType = words("OrderType", MARKET="market", LIMIT="limit", STOP="stop", STOP_LIMIT="stop_limit", TRAIL="trailing_stop", TRAIL_LIMIT="trailing_stop_limit", BRACKET="bracket", OCO="oco", OTO="oto",
                  SMART_LIMIT="smart_limit")
OrderClass = words("OrderClass", SIMPLE="", BRACKET="bracket", OCO="oco", OTO="oto", MULTILEG="multileg")
OrderStatus = words("OrderStatus", UNPROCESSED="unprocessed", SUBMITTED="submitted", OPEN="open", NEW="new", CANCELLING="cancelling", CANCELED="canceled", FILLED="fill", PARTIALLY_FILLED="partial_fill",
                    CASH_SETTLED="cash_settled", ERROR="error", EXPIRED="expired")


class Order:
    OrderSide, OrderType, OrderClass, OrderStatus = OrderSide, OrderType, OrderClass, OrderStatus
    Transaction = types.SimpleNamespace
    count = 0

    def __init__(self, strategy=None, asset=None, quantity=None, side=None, limit_price=None, stop_price=None, stop_limit_price=None, trail_price=None, trail_percent=None, take_profit_price=None,
                 stop_loss_price=None, stop_loss_limit_price=None, secondary_limit_price=None, secondary_stop_price=None, secondary_stop_limit_price=None, secondary_trail_price=None,
                 secondary_trail_percent=None, time_in_force="gtc", order_class=None, order_type=None, quote=None, tag="", **more):
        Order.count += 1
        kind = str(more.pop("type", None) or order_type or "")
        kind = {"trail": "trailing_stop", "smart_limit": "market"}.get(kind, kind)      # a smart limit walks from the middle to the other side
        self.strategy, self.asset, self.quote, self.tag, self.identifier = strategy, as_asset(asset), quote, tag, f"order-{Order.count}"
        self.side, self.quantity = str(side).lower() if side else side, abs(float(quantity)) if quantity is not None else None
        if self.quantity is not None and self.quantity == int(self.quantity):
            self.quantity = int(self.quantity)
        self.order_class = str(order_class or (kind if kind in ("bracket", "oco", "oto") else ""))
        target, loss = take_profit_price or secondary_limit_price, stop_loss_price or secondary_stop_price
        if self.order_class == "oco":      # an exit with a target and a stop
            target, loss, limit_price, stop_price = target or limit_price, loss or stop_price, None, None
        self.limit_price, self.stop_price, self.stop_limit_price, self.trail_price, self.trail_percent = limit_price, stop_price, stop_limit_price, trail_price, trail_percent
        self.take_profit_price, self.stop_loss_price = target, loss
        self.secondary_trail = secondary_trail_price, secondary_trail_percent
        self.time_in_force, self.status, self.avg_fill_price, self.transactions, self.child_orders, self.parent_identifier = str(time_in_force), "unprocessed", None, [], [], None
        self.order_type = kind if kind and kind not in ("bracket", "oco", "oto") else "trailing_stop" if trail_price or trail_percent else "stop_limit" if stop_price and (
            stop_limit_price or limit_price) else "limit" if limit_price else "stop" if stop_price else "market"
        self.custom_params, self.created_at, self.partners, self.best, self.hit, self.day = more.get("custom_params"), None, [], None, False, None

    type = property(lambda self: self.order_type)
    symbol = property(lambda self: self.asset.symbol)
    filled_price = property(lambda self: self.avg_fill_price)

    def add_child_order(self, order):
        order.parent_identifier = self.identifier
        self.child_orders.append(order)

    def get_fill_price(self):
        return self.avg_fill_price

    def is_buy_order(self):
        return str(self.side).startswith("buy")

    def is_sell_order(self):
        return not self.is_buy_order()

    def is_option(self):
        return self.asset.asset_type == "option"

    def is_filled(self):
        return self.status == "fill"

    def is_canceled(self):
        return self.status in ("canceled", "expired", "error")

    def is_active(self):
        return self.status in ("unprocessed", "submitted", "new", "open")

    def is_parent(self):
        return bool(self.child_orders)

    def wait_to_be_closed(self):
        return None

    wait_to_be_registered = wait_to_be_closed


class Position:
    def __init__(self, strategy, asset, quantity=0, orders=None, hold=0, available=0, avg_fill_price=None):
        self.strategy, self.asset, self.quantity, self.orders, self.avg_fill_price = strategy, asset, quantity, orders or [], avg_fill_price
        self.hold, self.available = hold, quantity

    symbol = property(lambda self: self.asset.symbol)
    avg_entry_price = property(lambda self: self.avg_fill_price)

    @property
    def current_price(self):
        return self.strategy.get_last_price(self.asset) if hasattr(self.strategy, "get_last_price") else None

    @property
    def market_value(self):
        return (self.current_price or 0.0) * float(self.quantity)

    @property
    def pnl(self):
        return ((self.current_price or 0.0) - (self.avg_fill_price or 0.0)) * float(self.quantity)

    @property
    def pnl_percent(self):
        return ((self.current_price or 0.0) / self.avg_fill_price - 1) * (1 if self.quantity > 0 else -1) if self.avg_fill_price else 0.0

    def get_selling_order(self, *args, **named):
        return Order(self.strategy, self.asset, abs(self.quantity), "sell" if self.quantity > 0 else "buy")


class Series:
    """one market's bars of the time frame an iteration needs, and its days"""

    def __init__(self, name: str, step: int):
        self.name, self.step = name, step
        self.t, self.o, self.h, self.l, self.c, self.v, self.scale = MARKET.bars(name, step)

    def at(self, now: int) -> int:
        """the number of the bar that holds the moment"""
        return int(np.searchsorted(self.t, now, "right")) - 1


class Strategy:
    parameters: dict = {}
    IS_BACKTESTABLE = True

    def __init__(self, *args, budget=100000, parameters=None, sleeptime="1M", name=None, broker=None, minutes_before_closing=1, minutes_before_opening=60, minutes_after_closing=0,
                 buy_trading_fees=(), sell_trading_fees=(), quote_asset=None, **more):
        for a in args:      # version 1: (name, budget, broker)
            if isinstance(a, str):
                name = name or a
            elif isinstance(a, (int, float)):
                budget = a
            else:
                broker = broker or a
        self.name, self.broker, self.budget = name or type(self).__name__, broker if broker is not None else Broker(), float(budget or 100000)
        self.parameters = {**{k: v for c in reversed(type(self).__mro__) for k, v in (getattr(c, "parameters", None) or {}).items()}, **(parameters or {})}
        self.sleeptime, self.minutes_before_closing, self.minutes_before_opening, self.minutes_after_closing = sleeptime, minutes_before_closing, minutes_before_opening, minutes_after_closing
        self.quote_asset, self.is_backtesting, self.first_iteration, self.vars = quote_asset or Asset("USD", "forex"), True, True, types.SimpleNamespace()
        self.timezone, self.pytz, self.risk_free_rate, self.logger, self.force_start_immediately = "America/New_York", NY, 0.0, Quiet("logger"), False
        self.indicators = Indicators(self)
        self.buy_trading_fees, self.sell_trading_fees = list(buy_trading_fees or ()), list(sell_trading_fees or ())
        self._cash, self._units, self._paid, self._open, self._all, self._now, self._series, self._step, self._hours = self.budget, {}, {}, [], [], MARKET.start, {}, 86400, None
        self._fills, self.stamps, self.values, self.worst, self.finished = [], [], [], [], False
        self.last_on_trading_iteration_datetime, self.portfolio_value_history = None, []

    # -- what a strategy fills in
    def _nothing(self, *a, **k):
        return None

    initialize = before_market_opens = before_starting_trading = on_trading_iteration = before_market_closes = after_market_closes = on_abrupt_closing = on_strategy_end = _nothing
    on_new_order = on_canceled_order = on_filled_order = on_partially_filled_order = on_bot_crash = on_parameters_updated = trace_stats = on_backtest_end = on_error_order = _nothing
    add_line = add_marker = add_ohlc = send_discord_message = send_message = set_custom_message = log_debug = _nothing

    def log_message(self, message, *more, **named):
        print(self.get_datetime(), message)

    log_info = log_warning = log_error = log_critical = log_message

    def write_backtest_settings(self, *a, **k):
        pass

    # -- the clock
    def get_datetime(self, *more, **named):
        return dt.datetime.fromtimestamp(self._now, NY)

    def get_timestamp(self):
        return float(self._now)

    def get_round_minute(self, timeshift=0):
        return self.get_datetime().replace(second=0) - dt.timedelta(minutes=timeshift)

    def get_round_day(self, timeshift=0):
        return self.get_datetime().replace(hour=0, minute=0, second=0) - dt.timedelta(days=timeshift)

    get_last_minute = get_round_minute
    get_last_day = get_round_day

    def get_datetime_range(self, length, timestep="minute", timeshift=None):
        end = self.get_datetime() - (timeshift or dt.timedelta())
        return end - dt.timedelta(seconds=length * seconds_of(timestep)), end

    def localize_datetime(self, at):
        return at.replace(tzinfo=NY)

    def to_default_timezone(self, at):
        return at.astimezone(NY)

    def set_market(self, market):
        self._hours = str(market).lower()

    def sleep(self, seconds, process_pending_orders=True):
        self._fill_now()

    # -- prices
    def _market(self, asset, quote=None):
        a = as_asset(asset)
        name = a.symbol
        if isinstance(asset, tuple) and len(asset) > 1:
            quote = asset[1]
        if a.asset_type in ("crypto", "forex", "crypto_future") and "/" not in str(name):
            q = as_asset(quote).symbol if quote is not None else "USD"
            name = f"{name}/{'USD' if q in CASH[:4] else q}" if str(name) not in CASH[:4] else f"{q}/{name}"
        return MARKET.market_of(str(name))

    def _bars(self, name, step=None) -> Series:
        step = step or self._step
        s = self._series.get((name, step))
        if s is None:
            s = self._series[(name, step)] = Series(name, step)
        return s

    def _price(self, name):
        s = self._bars(name)
        k = s.at(self._now)
        if k < 0:
            return None
        if self._late:      # the session's end
            return float(s.c[k])
        return float(s.o[k]) if self._now - s.t[k] < s.step else float(s.c[k])

    _late = False

    def get_last_price(self, asset=None, quote=None, exchange=None, *more, **named):
        a = as_asset(asset if asset is not None else named.get("symbol") or MARKET.main)
        if a.symbol in CASH and quote is None and a.asset_type != "stock":
            return 1.0
        if a.asset_type == "option":
            return None
        return self._price(self._market(asset if asset is not None else a, quote))

    def get_last_prices(self, assets, quote=None, exchange=None, **named):
        return {as_asset(a): self.get_last_price(a, quote) for a in assets}

    def get_quote(self, asset, quote=None, exchange=None, **named):
        return Quote(asset, self.get_last_price(asset, quote))

    def get_historical_prices(self, asset, length, timestep="", timeshift=None, quote=None, exchange=None, include_after_hours=True, **named):
        if isinstance(length, str):     # an author's (asset, "day", 30)
            length, timestep = timestep, length
        step = seconds_of(timestep) if timestep else (86400 if self._step >= 86400 else 60)
        name = self._market(asset, quote)
        s = self._bars(name, step)
        now = self._now
        if isinstance(timeshift, dt.timedelta):
            now -= int(timeshift.total_seconds())
        end = int(np.searchsorted(s.t, now, "right"))
        if end and s.t[end - 1] + step > now:        # the bar that holds the moment has not ended
            end -= 1
        if isinstance(timeshift, int):
            end -= timeshift
        a = max(end - int(1000 if length is None else length), 0)      # no length: what the live data source sends unasked
        if end <= a:
            return None
        at = pd.to_datetime(s.t[a:end], unit="s", utc=True)
        at = at.tz_localize(None).tz_localize(NY) if step >= 86400 else at.tz_convert(NY)
        c = s.c[a:end]
        df = pd.DataFrame({"open": s.o[a:end], "high": s.h[a:end], "low": s.l[a:end], "close": c.copy(), "volume": s.v[a:end], "dividend": 0.0, "stock_splits": 0.0}, index=at)
        df.index.name = "datetime"
        df["price_change"] = df["return"] = df["close"].pct_change()
        df["dividend_yield"] = 0.0
        if named.get("return_polars"):
            import polars
            df = polars.from_pandas(df.reset_index())
        return Bars(df, as_asset(asset))

    def get_historical_prices_for_assets(self, assets, length, timestep="minute", timeshift=None, chunk_size=100, max_workers=200, exchange=None, include_after_hours=True, **named):
        return {as_asset(a): self.get_historical_prices(a, length, timestep, timeshift) for a in assets}

    get_symbol_bars, get_bars = get_historical_prices, get_historical_prices_for_assets

    def get_yesterday_dividend(self, *a, **k):
        return 0.0

    def get_yesterday_dividends(self, assets, *a, **k):
        return {x: 0.0 for x in assets}

    # -- the account
    def get_cash(self):
        return self._cash

    cash = property(get_cash)

    def get_portfolio_value(self):
        return self._cash + sum(q * (self._price(name) or 0.0) for name, q in self._units.items())

    portfolio_value = property(get_portfolio_value)
    unspent_money = cash

    def get_position(self, asset, *more):
        name = self._market(asset)
        q = self._units.get(name)
        if not q:
            return None
        return Position(self, as_asset(self._paid[name][1]), int(q) if q == int(q) else q, avg_fill_price=self._paid[name][0])

    def get_positions(self, *more, **named):
        return [self.get_position(self._paid[name][1]) for name, q in list(self._units.items()) if q]

    positions = property(get_positions)
    get_tracked_position, get_tracked_positions = get_position, get_positions

    def get_asset_potential_total(self, asset):
        p = self.get_position(asset)
        return p.quantity if p else 0

    def get_parameters(self):
        return self.parameters

    def set_parameters(self, parameters):
        self.parameters.update(parameters or {})

    update_parameters = set_parameters

    # -- orders
    def create_asset(self, symbol, asset_type="stock", **named):
        return Asset(symbol, asset_type, **named)

    def create_order(self, asset, quantity=None, side=None, limit_price=None, stop_price=None, **named):
        if quantity is not None and not isinstance(quantity, str):
            quantity = float(quantity)
        return Order(self, asset, quantity, side, limit_price, stop_price, **named)

    def submit_order(self, order, **named):
        if order is None:
            return None
        if isinstance(order, (list, tuple)):
            return self.submit_orders(order)
        if not order.quantity or not order.side and order.order_class != "oco":
            order.status = "error"
            return order
        if order.asset.asset_type == "option":
            raise NotImplementedError("options have no prices here")
        order.status, order.created_at, order.day = "new", self.get_datetime(), self._now // 86400
        order.market = self._market((order.asset, order.quote) if order.quote is not None else order.asset)
        self._open.append(order)
        self._all.append(order)
        self.on_new_order(order)
        return order

    def submit_orders(self, orders, **named):
        return [self.submit_order(o) for o in orders]

    def modify_order(self, order, limit_price=None, stop_price=None):
        order.limit_price, order.stop_price = limit_price or order.limit_price, stop_price or order.stop_price

    def cancel_order(self, order):
        if order in self._open:
            self._open.remove(order)
            order.status = "canceled"
            self.on_canceled_order(order)

    def cancel_orders(self, orders):
        for o in list(orders):
            self.cancel_order(o)

    def cancel_open_orders(self):
        self.cancel_orders(self._open)

    def get_orders(self, *more, **named):
        return list(self._open)

    def get_order(self, identifier):
        return next((o for o in self._all if o.identifier == identifier), None)

    def get_selling_order(self, position):
        return position.get_selling_order()

    def close_position(self, asset, fraction=1.0, **named):
        p = asset if isinstance(asset, Position) else self.get_position(asset)
        if p is None:
            return None
        o = p.get_selling_order()
        o.quantity *= fraction
        return self.submit_order(o)

    def sell_all(self, cancel_open_orders=True, is_multileg=False, **named):
        if cancel_open_orders:
            self.cancel_open_orders()
        for p in self.get_positions():
            self.submit_order(p.get_selling_order())

    def close_positions(self, assets):
        for a in assets:
            self.close_position(a)

    def wait_for_order_execution(self, order=None, *more):
        self._fill_now()

    wait_for_orders_execution = wait_for_order_registration = wait_for_orders_registration = wait_for_order_execution
    await_market_to_open = await_market_to_close = _nothing

    def liquidate(self, *more):
        self.sell_all()

    # -- the engine
    def _book(self, order, price):
        """the order fills at price"""
        name, q = order.market, float(order.quantity) * (1 if order.is_buy_order() else -1)
        fees = self.buy_trading_fees if q > 0 else self.sell_trading_fees
        fee = sum(getattr(f, "flat_fee", 0.0) + getattr(f, "percent_fee", 0.0) * price * abs(q) + getattr(f, "per_contract_fee", 0.0) * abs(q) for f in fees)
        have = self._units.get(name, 0.0)
        left = round(have + q, 10)
        self._cash -= q * price + fee
        if left:
            paid = self._paid[name][0] if have else 0.0
            self._paid[name] = ((paid * have + price * q) / left if have * q >= 0 else paid if have * left > 0 else price, order.asset)
            self._units[name] = left
        else:
            self._units.pop(name, None)
        self._fills.append((name, self._now, q, price, fee))
        order.status, order.avg_fill_price = "fill", price
        order.transactions.append(types.SimpleNamespace(quantity=order.quantity, price=price))
        for other in order.partners:
            if other in self._open:
                self._open.remove(other)
                other.status = "canceled"
        kids = list(order.child_orders)
        if order.order_class in ("bracket", "oto") and not kids:
            kids = self._exits(order)
        for k in kids:
            if k.status == "unprocessed":
                k.partners = [x for x in kids if x is not k]
                k.status, k.market, k.day, k.created_at = "new", name, self._now // 86400, self.get_datetime()
                self._open.append(k)
                self._all.append(k)
        self.on_filled_order(self.get_position(order.asset) or Position(self, order.asset, 0), order, price, order.quantity, order.asset.multiplier or 1)

    def _exits(self, order):
        side, out = "sell" if order.is_buy_order() else "buy", []
        if order.take_profit_price:
            out.append(Order(self, order.asset, order.quantity, side, limit_price=float(order.take_profit_price)))
        if order.stop_loss_price or any(order.secondary_trail):
            out.append(Order(self, order.asset, order.quantity, side, stop_price=float(order.stop_loss_price) if order.stop_loss_price else None, trail_price=order.secondary_trail[0],
                             trail_percent=order.secondary_trail[1]))
        order.child_orders = out
        return out

    def _fill_now(self):
        """market orders, at the price of the moment"""
        for order in list(self._open):
            if order not in self._open:
                continue
            if order.order_class == "oco":
                if not order.side:
                    order.side = "sell"
                kids = self._exits(types.SimpleNamespace(is_buy_order=order.is_sell_order, asset=order.asset, quantity=order.quantity, take_profit_price=order.take_profit_price,
                                                         stop_loss_price=order.stop_loss_price, secondary_trail=order.secondary_trail))
                self._open.remove(order)
                order.status, order.child_orders = "open", kids
                for k in kids:
                    k.partners, k.status, k.market, k.day = [x for x in kids if x is not k], "new", order.market, order.day
                    self._open.append(k)
                    self._all.append(k)
            elif order.order_type == "market":
                price = self._price(order.market)
                if price is not None:
                    self._open.remove(order)
                    self._book(order, price)

    def _walk(self, until: int):
        """the waiting orders on the bars from the moment to `until`"""
        begin = self._now
        waiting = {o.market for o in self._open}
        for name in waiting:
            s = self._bars(name)
            a, b = int(np.searchsorted(s.t, begin, "left")), int(np.searchsorted(s.t, until, "left"))
            if s.step >= 86400:
                a = max(s.at(begin), 0)
                b = max(b, a + 1) if until > begin else a
            for k in range(a, b):
                self._now = max(int(s.t[k]), begin)
                for order in sorted((o for o in self._open if o.market == name), key=lambda o: o.order_type == "limit"):       # stops first
                    if order in self._open:
                        price = self._reach(order, float(s.o[k]), float(s.h[k]), float(s.l[k]))
                        if price is not None:
                            self._open.remove(order)
                            self._book(order, price)
                        elif order.time_in_force == "day" and self._now // 86400 > order.day:
                            self.cancel_order(order)
                if not any(o.market == name for o in self._open):
                    break
        self._now = begin

    @staticmethod
    def _reach(order, o, h, l):
        buy = order.is_buy_order()
        if order.order_type == "market":
            return o
        if order.order_type.startswith("trailing"):
            best = order.best if order.best is not None else o
            gap = float(order.trail_price) if order.trail_price else best * float(order.trail_percent)
            line = best + gap if buy else best - gap
            order.best = min(best, l) if buy else max(best, h)
            return (max(line, o) if h >= line else None) if buy else (min(line, o) if l <= line else None)
        if order.order_type in ("stop", "stop_limit") and not order.hit:
            stop = float(order.stop_price)
            if h < stop if buy else l > stop:
                return None
            order.hit = True
            at = max(stop, o) if buy else min(stop, o)
            limit = order.stop_limit_price or order.limit_price
            if order.order_type == "stop" or not limit or (at <= limit if buy else at >= limit):
                return at
            return None
        limit = float(order.stop_limit_price or order.limit_price) if order.order_type == "stop_limit" else float(order.limit_price)
        return (min(limit, o) if l <= limit else None) if buy else (max(limit, o) if h >= limit else None)

    def _mark(self):
        value = self.get_portfolio_value()
        low = self._cash
        for name, q in self._units.items():
            s = self._bars(name)
            k = max(s.at(self._now), 0)
            low += q * float(s.l[k] if q > 0 else s.h[k])
        self.stamps.append(self._now)
        self.values.append(value)
        self.worst.append(min(low, value))

    def _moments(self):
        """[(the moments of one trading day, its last moment)]"""
        step = max(seconds_of(self.sleeptime), 60)
        self._step = next((b for b in (86400, 14400, 3600, 1800, 900, 300, 60) if step >= b), 60)
        always = self._hours in ("24/7", "24/5", "us_futures", "cme_futures", "forex") or MARKET.is_share is False and self._hours is None and self._step < 86400
        if self._step >= 86400:
            t = MARKET.bars(MARKET.main, 86400)[0]
            t = t[(t >= MARKET.start) & (t < MARKET.end)][::max(step // 86400, 1)]
            for x in t:
                at = dt.datetime.fromtimestamp(int(x), dt.timezone.utc)
                yield [int(x) if self._hours == "24/7" else int(dt.datetime(at.year, at.month, at.day, 9, 30, tzinfo=NY).timestamp())]
            return
        t = MARKET.bars(MARKET.main, self._step)[0]
        t = t[(t >= MARKET.start) & (t < MARKET.end)]
        t = t[t % step == 0] if step < 86400 and 86400 % step == 0 and step % 3600 else t
        days = pd.to_datetime(t, unit="s", utc=True).tz_convert(NY)
        minute = np.asarray(days.hour * 60 + days.minute)
        if not always:
            keep = (minute >= 570) & (minute < 960 - max(self.minutes_before_closing, 0))
            t, days = t[keep], days[keep]
        edge = np.flatnonzero(np.diff(np.asarray(days.dayofyear))) + 1
        for part in np.split(t, edge):
            if len(part):
                yield part.tolist()

    def _run(self):
        given = {k: v for k, v in self.parameters.items() if k in inspect.signature(self.initialize).parameters}
        self.initialize(**given)
        self.before_starting_trading()
        n = 0
        for day in self._moments():
            self._now = day[0]
            self.before_market_opens()
            for i, now in enumerate(day):
                self._now = now
                self._late = False
                self._fill_now()
                self.on_trading_iteration()
                self.first_iteration = False
                self.last_on_trading_iteration_datetime = self.get_datetime()
                self._fill_now()
                if i + 1 < len(day):
                    self._walk(day[i + 1])
                    self._mark()
                n += 1
                if not n % 20 and MARKET.stop():
                    self.limited = True
                    self.finished = True
                    return
            end = day[-1] + (23400 if self._step >= 86400 else self._step)
            self._walk(end)
            self._now, self._late = end - 1 if self._step < 86400 else end - 60, True
            self.before_market_closes()
            self._fill_now()
            self.after_market_closes()
            self._mark()
            self._late = False
        self.on_strategy_end()
        self.finished = True

    def _start(self):
        if len(RUNS) < MAX_RUNS[0]:
            RUNS.append(self)
            self._run()

    @classmethod
    def run_backtest(cls, datasource_class=None, backtesting_start=None, backtesting_end=None, *args, budget=100000, parameters=None, name=None, buy_trading_fees=(), sell_trading_fees=(),
                     **named):
        known = {k: named[k] for k in ("sleeptime", "minutes_before_closing", "quote_asset") if named.get(k) is not None}
        s = cls(name=name, budget=budget or 100000, parameters=parameters or named.get("config"), buy_trading_fees=buy_trading_fees, sell_trading_fees=sell_trading_fees, **known)
        s._start()
        return Quiet("results"), s

    @classmethod
    def backtest(cls, *args, **named):
        if args and isinstance(args[0], str):       # version 1: (name, budget, datasource, start, end)
            named["name"], args = args[0], args[1:]
            if args and isinstance(args[0], (int, float)):
                named["budget"], args = args[0], args[1:]
        cls.run_backtest(*args, **named)
        return Quiet("results")

    def run_live(self):
        self._start()


class Trader:
    def __init__(self, *args, **named):
        self._strategies = []

    def add_strategy(self, strategy):
        self._strategies.append(strategy)

    def run_all(self, *args, **named):
        for s in self._strategies:
            s._start()
        return Quiet("results")

    run_all_async = run_all

    def stop_all(self, *args):
        pass


class Broker:
    IS_BACKTESTING_BROKER, name = True, "backtesting"

    def __init__(self, *args, **named):
        self.data_source = Quiet("data_source")

    def is_market_open(self):
        return True

    should_continue = is_market_open

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(name)


class DataSource:
    def __init__(self, *args, **named):
        self.args = named


class Data:
    def __init__(self, asset=None, df=None, *args, **named):
        self.asset, self.df = asset, df


SOURCES = """YahooDataBacktesting PandasDataBacktesting PolygonDataBacktesting CcxtBacktesting ThetaDataBacktesting DataBentoDataBacktesting AlpacaBacktesting InteractiveBrokersRESTBacktesting
 TradierBacktesting IbkrDataBacktesting RoutedBacktesting YahooData AlpacaData PandasData PolygonData CcxtData TradierData InteractiveBrokersData""".split()
BROKERS = "BacktestingBroker Alpaca Ccxt InteractiveBrokers InteractiveBrokersREST Tradier Schwab Bitunix Tradovate ProjectX ExampleBroker".split()
NAMES = dict(Strategy=Strategy, Asset=Asset, Order=Order, Position=Position, Bars=Bars, Quote=Quote, TradingFee=TradingFee, Trader=Trader, Broker=Broker, Data=Data, IS_BACKTESTING=True,
             ALPACA_CONFIG={"API_KEY": "", "API_SECRET": "", "PAPER": True}, ALPACA_TEST_CONFIG={}, BROKER=Broker(), LUMIWEALTH_API_KEY="", TradingSlippage=TradingFee, StrategyExecutor=Quiet("executor"),
             **{n: type(n, (DataSource,), {}) for n in SOURCES}, **{n: type(n, (Broker,), {}) for n in BROKERS})
PATHS = """lumibot lumibot.strategies lumibot.strategies.strategy lumibot.strategies._strategy lumibot.strategies.strategy_executor lumibot.traders lumibot.traders.trader lumibot.backtesting
 lumibot.backtesting.yahoo_backtesting lumibot.backtesting.backtesting_broker lumibot.backtesting.pandas_backtesting lumibot.brokers lumibot.brokers.alpaca lumibot.brokers.broker lumibot.brokers.ccxt
 lumibot.brokers.interactive_brokers lumibot.brokers.tradier lumibot.entities lumibot.entities.asset lumibot.entities.order lumibot.entities.position lumibot.entities.bars lumibot.entities.data
 lumibot.entities.trading_fee lumibot.credentials lumibot.data_sources lumibot.data_sources.alpaca_data lumibot.data_sources.yahoo_data lumibot.data_sources.pandas_data lumibot.tools
 lumibot.tools.indicators lumibot.tools.helpers lumibot.tools.lumibot_logger lumibot.constants lumibot.components lumibot.components.options_helper lumibot.components.vix_helper""".split()


def modules() -> dict:
    out = {}
    for name in PATHS:
        m = out[name] = module(name)
        m.__path__ = []
        if not name.startswith(("lumibot.tools", "lumibot.components")):
            vars(m).update(NAMES)
            m.__all__ = list(NAMES)
        head, _, last = name.rpartition(".")
        if head:
            setattr(out[head], last, m)
    out["timedelta"] = module("timedelta")      # a small package these strategies like: timedelta.Timedelta
    out["timedelta"].Timedelta = dt.timedelta
    out["lumibot.constants"].LUMIBOT_DEFAULT_PYTZ = out["lumibot"].LUMIBOT_DEFAULT_PYTZ = NY
    out["lumibot.constants"].LUMIBOT_DEFAULT_TIMEZONE = out["lumibot"].LUMIBOT_DEFAULT_TIMEZONE = "America/New_York"
    out["lumibot.constants"].LUMIBOT_CACHE_FOLDER = "cache"
    return out
