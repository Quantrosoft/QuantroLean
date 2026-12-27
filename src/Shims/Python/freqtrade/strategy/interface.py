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
"""IStrategy: the base class of a freqtrade strategy, with the defaults and callbacks the engine
(`quantrolean_shims.freqtrade_engine`) calls. Both interfaces work: the current one (populate_entry_trend /
populate_exit_trend, columns enter_long / exit_long / enter_short / exit_short / enter_tag / exit_tag) and the old one
(populate_buy_trend / populate_sell_trend, columns buy / sell / buy_tag; ticker_interval, use_sell_signal,
sell_profit_only, sell_profit_offset, ignore_roi_if_buy_signal, custom_sell). Interface version 1 methods without the
metadata argument are called with the frame only."""
from __future__ import annotations

import inspect
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from freqtrade.enums import CandleType, ExitCheckTuple, ExitType, RunMode, SignalDirection  # noqa: F401
from freqtrade.persistence import PairLocks
from freqtrade.strategy.hyper import HyperStrategyMixin
from freqtrade.strategy.informative_decorator import create_and_merge_informative

SellCheckTuple = ExitCheckTuple
SellType = ExitType

_OLD_ATTRS = {"ticker_interval": "timeframe", "use_sell_signal": "use_exit_signal", "sell_profit_only": "exit_profit_only",
              "sell_profit_offset": "exit_profit_offset", "ignore_roi_if_buy_signal": "ignore_roi_if_entry_signal"}


def _n_args(fn) -> int:
    """positional parameters of a bound method (self not counted)"""
    try:
        return len([p for p in inspect.signature(fn).parameters.values()
                    if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
    except (TypeError, ValueError):
        return 2


def call_flexible(fn, *args, **kwargs):
    """call a strategy callback with the keyword arguments its signature takes (old and new names both offered)"""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(*args, **kwargs)
    if any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values()):
        return fn(*args, **kwargs)
    names = set(sig.parameters)
    return fn(*args, **{k: v for k, v in kwargs.items() if k in names})


class _Wallets:
    def __init__(self, strategy):
        self._s = strategy

    def _total(self):
        return self._s.config.get("dry_run_wallet", 10000.0) + self._s._ft_closed_profit()

    def get_total_stake_amount(self):
        return self._total()

    def get_available_stake_amount(self):
        return self._total() - self._s._ft_open_stake()

    def get_free(self, currency=None):
        return self.get_available_stake_amount()

    def get_used(self, currency=None):
        return self._s._ft_open_stake()

    def get_total(self, currency=None):
        return self._total()

    def get_trade_stake_amount(self, pair=None, max_open_trades=None, edge=None, update=True):
        return self._s.config.get("stake_amount", 10000.0)

    def get_starting_balance(self):
        return self._s.config.get("dry_run_wallet", 10000.0)

    def get_all_balances(self):
        return {self._s.config.get("stake_currency", "USDT"): self._total()}

    def update(self, *a, **k):
        pass


def _returned_none(msg: str) -> TypeError:
    e = TypeError(msg)
    e.ql_caller_error = True  # freqtrade stops on such a strategy as well (it reads the columns of the result)
    return e


class IStrategy(HyperStrategyMixin):
    INTERFACE_VERSION: int = 3
    _ft_params_from_file: dict = {}
    minimal_roi: dict = {}
    stoploss: float = -1.0
    max_open_trades: float = 1
    trailing_stop: bool = False
    trailing_stop_positive: float | None = None
    trailing_stop_positive_offset: float = 0.0
    trailing_only_offset_is_reached: bool = False
    use_custom_stoploss: bool = False
    can_short: bool = False
    timeframe: str = ""
    order_types: dict = {"entry": "limit", "exit": "limit", "stoploss": "limit", "stoploss_on_exchange": False,
                         "stoploss_on_exchange_interval": 60}
    order_time_in_force: dict = {"entry": "GTC", "exit": "GTC"}
    process_only_new_candles: bool = True
    use_exit_signal: bool = True
    exit_profit_only: bool = False
    exit_profit_offset: float = 0.0
    ignore_roi_if_entry_signal: bool = False
    position_adjustment_enable: bool = False
    max_entry_position_adjustment: int = -1
    ignore_buying_expired_candle_after: int = 0
    disable_dataframe_checks: bool = False
    startup_candle_count: int = 0
    protections: list = []
    plot_config: dict = {}
    __source__: str = ""

    def __init__(self, config: dict) -> None:
        self.config = config
        self.dp = None
        self.wallets = None
        self._last_candle_seen_per_pair: dict = {}
        self._ft_engine = None
        self.market_direction = None
        # the old attribute names win when a strategy sets only them
        for old, new in _OLD_ATTRS.items():
            if old in _class_attrs(type(self)) and new not in _class_attrs(type(self), stop=IStrategy):
                setattr(self, new, getattr(self, old))
        if not getattr(self, "timeframe", ""):
            self.timeframe = config.get("timeframe", "5m")
        self._ft_params_from_file = self.ft_load_params_from_file()   # [PARAMETER-FILE]
        self.ft_load_hyper_params(config.get("runmode") == RunMode.HYPEROPT)
        self._ft_informative = []
        for name in dir(type(self)):
            fn = getattr(type(self), name, None)
            for inf in getattr(fn, "_ft_informative", []) or []:
                self._ft_informative.append((inf, fn))

    # -------------------------------------------------------------------- the methods a strategy writes
    def populate_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return dataframe

    def populate_entry_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return dataframe

    def populate_exit_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return dataframe

    def populate_buy_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """the old entry method (interface version 2): the frame unchanged unless a strategy writes it"""
        return dataframe

    def populate_sell_trend(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """the old exit method (interface version 2): the frame unchanged unless a strategy writes it"""
        return dataframe

    def informative_pairs(self):
        return []

    def bot_start(self, **kwargs) -> None:
        pass

    def bot_loop_start(self, current_time: datetime = None, **kwargs) -> None:
        pass

    def check_buy_timeout(self, pair, trade, order, current_time=None, **kwargs) -> bool:
        return False

    def check_sell_timeout(self, pair, trade, order, current_time=None, **kwargs) -> bool:
        return False

    def check_entry_timeout(self, pair, trade, order, current_time=None, **kwargs) -> bool:
        return self.check_buy_timeout(pair, trade, order, current_time=current_time, **kwargs)

    def check_exit_timeout(self, pair, trade, order, current_time=None, **kwargs) -> bool:
        return self.check_sell_timeout(pair, trade, order, current_time=current_time, **kwargs)

    def confirm_trade_entry(self, pair, order_type, amount, rate, time_in_force, current_time=None, entry_tag=None,
                            side="long", **kwargs) -> bool:
        return True

    def confirm_trade_exit(self, pair, trade, order_type, amount, rate, time_in_force, exit_reason=None,
                           current_time=None, **kwargs) -> bool:
        return True

    def order_filled(self, pair, trade, order, current_time, **kwargs) -> None:
        pass

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill=False, **kwargs):
        return self.stoploss

    def custom_entry_price(self, pair, trade, current_time, proposed_rate, entry_tag, side, **kwargs) -> float:
        return proposed_rate

    def custom_exit_price(self, pair, trade, current_time, proposed_rate, current_profit, exit_tag, **kwargs) -> float:
        return proposed_rate

    def custom_sell(self, pair, trade, current_time, current_rate, current_profit, **kwargs):
        return None

    def custom_exit(self, pair, trade, current_time, current_rate, current_profit, **kwargs):
        return self.custom_sell(pair, trade, current_time, current_rate, current_profit, **kwargs)

    def custom_stake_amount(self, pair, current_time, current_rate, proposed_stake, min_stake, max_stake, leverage=1.0,
                            entry_tag=None, side="long", **kwargs) -> float:
        return proposed_stake

    def adjust_trade_position(self, trade, current_time, current_rate, current_profit, min_stake, max_stake,
                              current_entry_rate=None, current_exit_rate=None, current_entry_profit=None,
                              current_exit_profit=None, **kwargs):
        return None

    def adjust_entry_price(self, trade, order, pair, current_time, proposed_rate, current_order_rate, entry_tag, side,
                           **kwargs):
        return current_order_rate

    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage, entry_tag, side, **kwargs):
        return 1.0

    def plot_annotations(self, pair, start_date, end_date, dataframe, **kwargs):
        return []

    # -------------------------------------------------------------------- locks
    def lock_pair(self, pair: str, until: datetime, reason: str | None = None, side: str = "*") -> None:
        PairLocks.lock_pair(pair, until, reason, side=side)

    def unlock_pair(self, pair: str) -> None:
        PairLocks.unlock_pair(pair)

    def unlock_reason(self, reason: str) -> None:
        PairLocks.unlock_reason(reason)

    def is_pair_locked(self, pair: str, *, candle_date: datetime | None = None, side: str = "*") -> bool:
        return PairLocks.is_pair_locked(pair, candle_date, side=side)

    # -------------------------------------------------------------------- what the engine calls
    def _ft_closed_profit(self):
        return self._ft_engine.closed_profit() if self._ft_engine else 0.0

    def _ft_open_stake(self):
        return self._ft_engine.open_stake() if self._ft_engine else 0.0

    def ft_bot_start(self):
        self.wallets = _Wallets(self)
        call_flexible(self.bot_start)

    def _overridden(self, name: str) -> bool:
        return getattr(type(self), name, None) is not getattr(IStrategy, name, None)

    def advise_indicators(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        for inf, fn in self._ft_informative:
            dataframe = create_and_merge_informative(self, dataframe, metadata, inf, fn)
        if _n_args(self.populate_indicators) <= 1:
            return self.populate_indicators(dataframe)
        return self.populate_indicators(dataframe, metadata)

    def advise_entry(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """the entry method of either interface; an old `buy` / `buy_tag` column becomes enter_long / enter_tag
        whenever the frame has no enter_long column (also when the new method wrote the old column). As freqtrade
        does, the frame has an empty enter_tag column before the method runs (strategies read it); an old buy_tag
        column replaces it."""
        dataframe.loc[:, "enter_tag"] = ""
        if self._overridden("populate_entry_trend"):
            df = self.populate_entry_trend(dataframe, metadata)
        else:
            fn = getattr(self, "populate_buy_trend", None)
            if fn is None:
                return dataframe
            df = fn(dataframe) if _n_args(fn) <= 1 else fn(dataframe, metadata)
        if df is not None and "enter_long" not in df.columns:
            if "buy_tag" in df.columns:
                df = df.drop(columns=["enter_tag"])
            df = df.rename(columns={"buy": "enter_long", "buy_tag": "enter_tag"})
        return df

    def advise_exit(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """the exit method of either interface; an old `sell` column becomes exit_long when there is none. As
        freqtrade does, the frame has an empty exit_tag column before the method runs; an old sell_tag column
        replaces it."""
        dataframe.loc[:, "exit_tag"] = ""
        if self._overridden("populate_exit_trend"):
            df = self.populate_exit_trend(dataframe, metadata)
        else:
            fn = getattr(self, "populate_sell_trend", None)
            if fn is None:
                return dataframe
            df = fn(dataframe) if _n_args(fn) <= 1 else fn(dataframe, metadata)
        if df is not None and "exit_long" not in df.columns:
            df = df.rename(columns={"sell": "exit_long"})
        if df is not None and "sell_tag" in df.columns:
            df = df.drop(columns=["exit_tag"], errors="ignore").rename(columns={"sell_tag": "exit_tag"})
        return df

    def advise_buy(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """advise_entry under its older name, which strategies that combine others still call; the signal is in `buy` too"""
        df = self.advise_entry(dataframe, metadata)
        return df.assign(buy=df["enter_long"]) if df is not None and "enter_long" in df.columns else df

    def advise_sell(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """advise_exit under its older name; the signal is in `sell` too"""
        df = self.advise_exit(dataframe, metadata)
        return df.assign(sell=df["exit_long"]) if df is not None and "exit_long" in df.columns else df

    def ft_advise(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        """indicators, entry and exit signals; signal columns the strategy did not set are added as 0 / None"""
        df = self.advise_indicators(dataframe, metadata)
        if df is None:
            raise _returned_none("populate_indicators returned None (it must return the dataframe)")
        df = self.advise_entry(df, metadata)
        if df is None:
            raise _returned_none("the entry method returned None (it must return the dataframe)")
        df = self.advise_exit(df, metadata)
        if df is None:
            raise _returned_none("the exit method returned None (it must return the dataframe)")
        for col in ("enter_long", "enter_short", "exit_long", "exit_short"):
            if col not in df.columns:
                df[col] = 0
        for col in ("enter_tag", "exit_tag"):
            if col not in df.columns:
                df[col] = None
        return df

    # old method name some strategies call on themselves
    def analyze_ticker(self, dataframe: pd.DataFrame, metadata: dict) -> pd.DataFrame:
        return self.ft_advise(dataframe, metadata)

    def get_strategy_name(self) -> str:
        return type(self).__name__


def _class_attrs(cls, stop=None):
    names = set()
    for c in cls.__mro__:
        if c is stop or c is object:
            break
        names |= set(vars(c))
    return names


__all__ = ["IStrategy", "SellCheckTuple", "SellType", "ExitCheckTuple", "ExitType", "call_flexible"]
