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
"""Trades, orders and pair locks as freqtrade strategies see them in their callbacks.

The engine (`quantrolean_shims.freqtrade_engine`) keeps all trades of a run in memory (`LocalTrade.bt_trades`,
`bt_trades_open`); the query helpers (`Trade.get_trades_proxy`, `Trade.get_trades(...)`, `Trade.get_open_trades`) read
them, there is no database. Profit rules (freqtrade's): open value = amount x open rate x (1 + fee) for a long,
x (1 - fee) for a short; close value = amount x rate x (1 - fee) for a long, x (1 + fee) for a short; profit ratio =
close / open - 1 for a long, 1 - close / open for a short, times the leverage."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _utc(d):
    if d is None:
        return None
    if hasattr(d, "to_pydatetime"):
        d = d.to_pydatetime()
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class Order:
    def __init__(self, ft_order_side: str, side: str, price: float, amount: float, order_date, order_type: str = "market",
                 ft_pair: str = "", ft_order_tag: str | None = None, status: str = "closed", **kw):
        self.ft_order_side = ft_order_side
        self.side = side
        self.order_type = order_type
        self.ft_pair = ft_pair
        self.price = price
        self.average = price
        self.amount = amount
        self.filled = amount if status == "closed" else 0.0
        self.remaining = 0.0 if status == "closed" else amount
        self.cost = price * amount
        self.status = status
        self.ft_is_open = status != "closed"
        self.order_date = _utc(order_date)
        self.order_filled_date = self.order_date if status == "closed" else None
        self.ft_order_tag = ft_order_tag
        self.stake_amount = kw.get("stake_amount", self.cost)
        self.order_id = kw.get("order_id", f"bt-{id(self)}")
        self.ft_fee_base = None
        self.funding_fee = 0.0

    @property
    def order_date_utc(self):
        return self.order_date

    @property
    def order_filled_utc(self):
        return self.order_filled_date

    @property
    def safe_price(self):
        return self.average or self.price

    @property
    def safe_filled(self):
        return self.filled

    @property
    def safe_amount(self):
        return self.amount

    @property
    def safe_cost(self):
        return self.cost

    @property
    def safe_remaining(self):
        return self.remaining

    @property
    def safe_fee_base(self):
        return 0.0

    @property
    def safe_amount_after_fee(self):
        return self.filled

    def __repr__(self):
        return f"Order({self.ft_order_side} {self.amount:.8f} @ {self.price:.8f} {self.status})"


class _Query(list):
    """the few query-object calls strategies chain on Trade.get_trades(...)"""

    def all(self):
        return list(self)

    def first(self):
        return self[0] if self else None

    def count(self, *a):
        return len(self)

    def order_by(self, *a, **k):
        return self

    def filter(self, *a, **k):
        return self

    def limit(self, n):
        return _Query(self[:n])


class LocalTrade:
    bt_trades: list = []
    bt_trades_open: list = []
    bt_trades_open_pp: dict = {}
    bt_open_open_trade_count = 0
    total_profit = 0.0
    _next_id = 1

    def __init__(self, pair: str, open_rate: float, amount: float, stake_amount: float, open_date, is_short: bool = False,
                 fee_open: float = 0.001, fee_close: float = 0.001, leverage: float = 1.0, enter_tag: str | None = None,
                 exchange: str = "binance", strategy: str = "", timeframe: int = 0, trading_mode: str = "spot", **kw):
        self.id = LocalTrade._next_id
        LocalTrade._next_id += 1
        self.pair = pair
        base, _, quote = pair.partition("/")
        self.base_currency = base
        self.stake_currency = quote.split(":")[0] or "USDT"
        self.exchange = exchange
        self.strategy = strategy
        self.timeframe = timeframe
        self.trading_mode = trading_mode
        self.is_open = True
        self.is_short = bool(is_short)
        self.leverage = float(leverage or 1.0)
        self.fee_open = fee_open
        self.fee_close = fee_close
        self.fee_open_cost = None
        self.fee_close_cost = None
        self.open_rate = float(open_rate)
        self.open_rate_requested = float(open_rate)
        self.amount = float(amount)
        self.amount_requested = float(amount)
        self.stake_amount = float(stake_amount)
        self.max_stake_amount = float(stake_amount)
        self.open_date = _utc(open_date)
        self.close_date = None
        self.close_rate = None
        self.close_rate_requested = None
        self.close_profit = None
        self.close_profit_abs = None
        self.realized_profit = 0.0
        self.stop_loss = None
        self.stop_loss_pct = None
        self.initial_stop_loss = None
        self.initial_stop_loss_pct = None
        self.is_stop_loss_trailing = False
        self.stoploss_order_id = None
        self.stoploss_last_update = None
        self.max_rate = float(open_rate)
        self.min_rate = float(open_rate)
        self.exit_reason = None
        self.exit_order_status = None
        self.enter_tag = enter_tag
        self.liquidation_price = None
        self.interest_rate = 0.0
        self.funding_fees = 0.0
        self.orders: list[Order] = []
        self._custom = {}
        self.contract_size = 1.0
        self.precision_mode = None
        self.amount_precision = None
        self.price_precision = None

    # ------------------------------------------------------------------ names
    @property
    def open_date_utc(self):
        return self.open_date

    @property
    def close_date_utc(self):
        return self.close_date

    @property
    def entry_side(self):
        return "sell" if self.is_short else "buy"

    @property
    def exit_side(self):
        return "buy" if self.is_short else "sell"

    @property
    def trade_direction(self):
        return "short" if self.is_short else "long"

    @property
    def sell_reason(self):
        return self.exit_reason

    @property
    def buy_tag(self):
        return self.enter_tag

    @property
    def safe_base_currency(self):
        return self.base_currency

    @property
    def safe_quote_currency(self):
        return self.stake_currency

    @property
    def open_trade_value(self):
        return self._open_value(self.amount, self.open_rate)

    @property
    def has_open_orders(self):
        return any(o.ft_is_open for o in self.orders)

    @property
    def open_orders(self):
        return [o for o in self.orders if o.ft_is_open]

    @property
    def open_orders_count(self):
        return len(self.open_orders)

    @property
    def open_entry_or_exit_orders(self):
        return self.open_orders

    @property
    def nr_of_successful_entries(self):
        return len(self.select_filled_orders(self.entry_side))

    @property
    def nr_of_successful_exits(self):
        return len(self.select_filled_orders(self.exit_side))

    @property
    def nr_of_successful_buys(self):
        return self.nr_of_successful_entries

    @property
    def nr_of_successful_sells(self):
        return self.nr_of_successful_exits

    @property
    def date_last_filled_utc(self):
        filled = [o.order_filled_date for o in self.orders if o.order_filled_date]
        return max(filled) if filled else self.open_date

    @property
    def date_entry_fill_utc(self):
        return self.open_date

    @property
    def fully_canceled_entry_order_count(self):
        return 0

    @property
    def canceled_exit_order_count(self):
        return 0

    @property
    def is_futures(self):
        return self.trading_mode == "futures"

    # ------------------------------------------------------------------ profit
    def _open_value(self, amount, open_rate):
        v = amount * open_rate
        return v * (1 - self.fee_open) if self.is_short else v * (1 + self.fee_open)

    def calc_close_trade_value(self, rate: float, amount: float | None = None) -> float:
        amount = self.amount if amount is None else amount
        v = amount * rate
        return v * (1 + self.fee_close) if self.is_short else v * (1 - self.fee_close)

    def calc_profit(self, rate: float, amount: float | None = None, open_rate: float | None = None) -> float:
        amount = self.amount if amount is None else amount
        ov = self._open_value(amount, self.open_rate if open_rate is None else open_rate)
        cv = self.calc_close_trade_value(rate, amount)
        return ov - cv if self.is_short else cv - ov

    def calc_profit_ratio(self, rate: float | None = None, amount: float | None = None,
                          open_rate: float | None = None) -> float:
        if rate is None:
            rate = self.close_rate
        amount = self.amount if amount is None else amount
        ov = self._open_value(amount, self.open_rate if open_rate is None else open_rate)
        if ov == 0:
            return 0.0
        cv = self.calc_close_trade_value(rate, amount)
        r = (1 - cv / ov) if self.is_short else (cv / ov - 1)
        return r * self.leverage

    def calc_profit_combined(self, rate, amount=None, open_rate=None):
        return self.calc_profit(rate, amount, open_rate)

    # ------------------------------------------------------------------ stops
    def adjust_min_max_rates(self, current_price: float, current_price_low: float | None = None) -> None:
        self.max_rate = max(current_price, self.max_rate or self.open_rate)
        self.min_rate = min(current_price_low if current_price_low is not None else current_price,
                            self.min_rate or self.open_rate)

    def _stop_price(self, price, stoploss):
        d = abs(stoploss) / self.leverage
        return price * (1 + d) if self.is_short else price * (1 - d)

    def set_stop_loss(self, loss: float, stoploss: float):
        self.stop_loss = loss
        self.stop_loss_pct = -1 * abs(stoploss)

    def adjust_stop_loss(self, current_price: float, stoploss: float | None, initial: bool = False,
                         allow_refresh: bool = False) -> None:
        """the first call sets the initial stop; later calls only tighten it (a long's stop moves up, a short's down)"""
        if stoploss is None or (initial and self.initial_stop_loss_pct is not None):
            return
        new = self._stop_price(current_price, stoploss)
        if self.initial_stop_loss_pct is None:
            self.set_stop_loss(new, stoploss)
            self.initial_stop_loss = new
            self.initial_stop_loss_pct = -1 * abs(stoploss)
            return
        tighter = new < self.stop_loss if self.is_short else new > self.stop_loss
        if tighter or (allow_refresh and new == self.stop_loss):
            self.set_stop_loss(new, stoploss)
            self.is_stop_loss_trailing = True

    # ------------------------------------------------------------------ orders
    def select_order(self, order_side: str | None = None, is_open: bool | None = None, only_filled: bool = False):
        cands = [o for o in self.orders if (order_side is None or o.ft_order_side == order_side)
                 and (is_open is None or o.ft_is_open == is_open) and (not only_filled or o.status == "closed")]
        return cands[-1] if cands else None

    def select_order_by_order_id(self, order_id):
        return next((o for o in self.orders if o.order_id == order_id), None)

    def select_filled_orders(self, order_side: str | None = None):
        return [o for o in self.orders if (order_side is None or o.ft_order_side == order_side)
                and o.status == "closed" and o.filled]

    def select_filled_or_open_orders(self):
        return [o for o in self.orders if o.status == "closed" or o.ft_is_open]

    def recalc_trade_from_orders(self, is_closing: bool = False):
        entries = self.select_filled_orders(self.entry_side)
        exits = self.select_filled_orders(self.exit_side)
        amt = sum(o.filled for o in entries)
        if amt > 0:
            self.open_rate = sum(o.filled * o.safe_price for o in entries) / amt
        self.amount = amt - sum(o.filled for o in exits)
        self.stake_amount = self.amount * self.open_rate / self.leverage
        self.max_stake_amount = max(self.max_stake_amount, sum(o.cost for o in entries) / self.leverage)

    # ------------------------------------------------------------------ custom data
    def get_custom_data(self, key: str, default: Any = None):
        return self._custom.get(key, default)

    def set_custom_data(self, key: str, value: Any):
        self._custom[key] = value

    def get_all_custom_data(self):
        return [type("CustomData", (), {"cd_key": k, "value": v})() for k, v in self._custom.items()]

    def to_json(self, minified: bool = False):
        return {"trade_id": self.id, "pair": self.pair, "is_open": self.is_open, "is_short": self.is_short,
                "open_date": str(self.open_date), "close_date": str(self.close_date), "open_rate": self.open_rate,
                "close_rate": self.close_rate, "amount": self.amount, "stake_amount": self.stake_amount,
                "profit_ratio": self.close_profit, "profit_abs": self.close_profit_abs, "exit_reason": self.exit_reason,
                "enter_tag": self.enter_tag}

    def __repr__(self):
        return f"Trade(id={self.id}, pair={self.pair}, amount={self.amount:.8f}, open_rate={self.open_rate:.8f}, open_since={self.open_date})"

    # ------------------------------------------------------------------ queries over the run's trades
    @classmethod
    def reset_trades(cls):
        LocalTrade.bt_trades = []
        LocalTrade.bt_trades_open = []
        LocalTrade.bt_trades_open_pp = {}
        LocalTrade.bt_open_open_trade_count = 0
        LocalTrade.total_profit = 0.0
        LocalTrade._next_id = 1

    @staticmethod
    def get_trades_proxy(*, pair: str | None = None, is_open: bool | None = None, open_date: datetime | None = None,
                         close_date: datetime | None = None):
        if is_open is True:
            ts = list(LocalTrade.bt_trades_open)
        elif is_open is False:
            ts = list(LocalTrade.bt_trades)
        else:
            ts = list(LocalTrade.bt_trades) + list(LocalTrade.bt_trades_open)
        if pair:
            ts = [t for t in ts if t.pair == pair]
        if open_date:
            ts = [t for t in ts if t.open_date > _utc(open_date)]
        if close_date:
            ts = [t for t in ts if t.close_date and t.close_date > _utc(close_date)]
        return ts

    @staticmethod
    def get_open_trades():
        return list(LocalTrade.bt_trades_open)

    @staticmethod
    def get_open_trade_count():
        return len(LocalTrade.bt_trades_open)

    @staticmethod
    def get_trades(trade_filter=None, include_orders: bool = True):
        return _Query(LocalTrade.bt_trades + LocalTrade.bt_trades_open)

    @staticmethod
    def get_trades_query(trade_filter=None, include_orders: bool = True):
        return Trade.get_trades(trade_filter, include_orders)

    @staticmethod
    def get_open_trades_without_assigned_fees():
        return []

    @staticmethod
    def get_closed_trades_without_assigned_fees():
        return []

    @staticmethod
    def get_total_closed_profit():
        return sum(t.close_profit_abs or 0.0 for t in LocalTrade.bt_trades)

    @staticmethod
    def total_open_trades_stakes():
        return sum(t.stake_amount for t in LocalTrade.bt_trades_open)

    @staticmethod
    def get_overall_performance(minutes=None):
        per = {}
        for t in LocalTrade.bt_trades:
            p = per.setdefault(t.pair, {"pair": t.pair, "profit": 0.0, "profit_ratio": 0.0, "profit_abs": 0.0, "count": 0})
            p["profit_abs"] += t.close_profit_abs or 0.0
            p["profit_ratio"] += t.close_profit or 0.0
            p["profit"] = p["profit_ratio"]
            p["count"] += 1
        return sorted(per.values(), key=lambda x: -x["profit_abs"])

    @staticmethod
    def get_best_pair(start_date=None):
        perf = Trade.get_overall_performance()
        return (perf[0]["pair"], perf[0]["profit_ratio"]) if perf else None

    @staticmethod
    def stoploss_reinitialization(desired_stoploss):
        pass

    @staticmethod
    def commit():
        pass

    @staticmethod
    def rollback():
        pass


class Trade(LocalTrade):
    use_db = False
    session = None
    query = None


class PairLock:
    def __init__(self, pair, lock_time, lock_end_time, reason, side="*"):
        self.pair = pair
        self.lock_time = lock_time
        self.lock_end_time = lock_end_time
        self.reason = reason
        self.side = side
        self.active = True

    @property
    def lock_end_time_utc(self):
        return self.lock_end_time


class PairLocks:
    use_db = False
    locks: list = []
    timeframe = ""
    now = None   # the engine sets the candle time

    @staticmethod
    def reset_locks():
        PairLocks.locks = []

    @staticmethod
    def _now(now=None):
        return _utc(now) or PairLocks.now or datetime.now(timezone.utc)

    @staticmethod
    def lock_pair(pair: str, until: datetime, reason: str | None = None, *, now: datetime | None = None, side: str = "*"):
        lk = PairLock(pair, PairLocks._now(now), _utc(until), reason, side)
        PairLocks.locks.append(lk)
        return lk

    @staticmethod
    def get_pair_locks(pair: str | None, now: datetime | None = None, side: str = "*"):
        n = PairLocks._now(now)
        return [lk for lk in PairLocks.locks if lk.active and lk.lock_end_time > n
                and (pair is None or lk.pair in (pair, "*")) and (side == "*" or lk.side in ("*", side))]

    @staticmethod
    def get_pair_longest_lock(pair, now=None, side="*"):
        locks = PairLocks.get_pair_locks(pair, now, side)
        return max(locks, key=lambda lk: lk.lock_end_time) if locks else None

    @staticmethod
    def unlock_pair(pair: str, now: datetime | None = None, side: str = "*"):
        for lk in PairLocks.get_pair_locks(pair, now, side):
            lk.active = False

    @staticmethod
    def unlock_reason(reason: str, now: datetime | None = None):
        for lk in PairLocks.locks:
            if lk.reason == reason:
                lk.active = False

    @staticmethod
    def is_global_lock(now=None, side="*"):
        return bool(PairLocks.get_pair_locks("*", now, side))

    @staticmethod
    def is_pair_locked(pair: str, now: datetime | None = None, side: str = "*"):
        return bool(PairLocks.get_pair_locks(pair, now, side))

    @staticmethod
    def get_all_locks():
        return list(PairLocks.locks)


class CustomDataWrapper:
    @staticmethod
    def get_custom_data(trade_id=None, key=None):
        return []

    @staticmethod
    def set_custom_data(trade_id, key, value):
        pass


def init_db(*a, **k):
    pass


__all__ = ["Order", "LocalTrade", "Trade", "PairLock", "PairLocks", "CustomDataWrapper", "init_db"]
