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
"""The freqtrade backtest engine of the shim: one strategy, one pair, the rules of a freqtrade backtest.

Per candle i (its open time is the "current time"):
  signals   the strategy's entry / exit columns of candle i-1 (a signal is known when its candle has closed);
            an entry needs enter == 1 and no exit signal (and no opposite entry) on the same candle
  entry     at the open of candle i (a custom_entry_price inside the candle's range fills at that price, outside it the
            entry is skipped); confirm_trade_entry may refuse; the initial stop = open rate x (1 - |stoploss|)
  adjust    position_adjustment_enable: adjust_trade_position at the open (positive stake adds, negative reduces)
  exits     checked on every candle a trade is open, the entry candle included, in this order: exit signal / custom_exit,
            stoploss (the low reaches the stop; trailing / custom stops are moved with the high first), ROI (the
            high reaches open x (1 + roi + fees) for the trade's age in minutes), trailing stop. Close prices: exit
            signal and custom exit at the open; stop at the stop price (at the open when the whole candle is beyond
            it; on the entry candle a trailing stop exits at the worst case the rules allow); ROI at the ROI price, at
            the open when a new ROI step starts at the candle open and the open is beyond it
  end       a trade still open after the last candle is closed at that candle's close ("force_exit")
[MINUTE-EXITS] detail = a frame of finer candles of the same pair (1 minute): while a trade is open, the exits are
            checked on every fine candle inside candle i instead of once on candle i (exit signal and entries still at
            candle i's open). On one coarse candle the stop is moved with the candle's high before its low is looked
            at, so a trailing stop closer than the candle's range always leaves at the high less the trail - a price
            order inside the candle nobody measured. trail_next=True is the cautious bound on the fine candles: a stop
            moved by a fine candle's high counts from the NEXT fine candle on, and a fine candle that opens beyond the
            stop fills at its open. The real result lies between the two; ticks decide.
Fees 0.1 % per side; stake per entry constant (ConstantInvest: 99 % of the 10000 start, never the grown balance).
Equity per candle = start + closed profit + the open trade valued at the candle's worst price (low for a long, high
for a short) - the drawdown is measured on that.
Short trades work the same mirrored when the strategy sets can_short. No leverage, no funding."""
from __future__ import annotations

import math
import traceback
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from freqtrade.enums import ExitCheckTuple, ExitType, RunMode
from freqtrade.persistence import LocalTrade, Order, PairLocks, Trade
from freqtrade.strategy.interface import IStrategy, call_flexible

START_BALANCE = 10000.0
STAKE_RATIO = 0.99
FEE = 0.001


class StrategyError(Exception):
    """a defect of the strategy that the engine detects itself; the worker reports it as the strategy's error"""


NUMERIC_ATTRS = ("stoploss", "trailing_stop_positive", "trailing_stop_positive_offset")


def check_numeric_attributes(strategy) -> None:
    """freqtrade reads these as plain numbers; a hyperopt parameter object assigned to one cannot be used as a stop"""
    for name in NUMERIC_ATTRS:
        v = getattr(strategy, name, None)
        if v is not None and not isinstance(v, (int, float, np.integer, np.floating)):
            raise StrategyError(f"{name} is a {type(v).__name__}, not a number")


class Engine:
    def __init__(self, strategy: IStrategy, pair: str, dp, timeframe: str, fee: float = FEE,
                 start_balance: float = START_BALANCE, detail: pd.DataFrame | None = None,
                 trail_next: bool = False):
        self.s = strategy
        self.pair = pair
        self.dp = dp
        self.tf = timeframe
        self.tf_min = max(1, _tf_minutes(timeframe))
        self.detail, self.trail_next, self.hit_level = detail, trail_next, None   # [MINUTE-EXITS]
        self.step_min = 1 if detail is not None else self.tf_min
        self.fee = fee
        self.start_balance = start_balance
        self.stake = start_balance * STAKE_RATIO
        self.trades: list[Trade] = []
        self.trade: Trade | None = None
        self.callback_errors: dict = {}
        self.entries_refused = 0
        self.closed = 0.0
        strategy._ft_engine = self
        check_numeric_attributes(strategy)
        roi = getattr(strategy, "minimal_roi", {}) or {}
        self.roi = sorted(((int(float(k)), float(v)) for k, v in roi.items()), key=lambda kv: kv[0])

    # ------------------------------------------------------------------ helpers for the strategy's wallet
    def closed_profit(self):
        return self.closed

    def open_stake(self):
        return self.trade.stake_amount if self.trade else 0.0

    def _safe(self, name, fn, default, *args, **kwargs):
        try:
            return call_flexible(fn, *args, **kwargs)
        except Exception as e:  # a failing callback keeps its default, as freqtrade's safe wrapper does
            k = f"{name}: {type(e).__name__}: {e}"[:300]
            if k not in self.callback_errors:
                self.callback_errors[k] = traceback.format_exc(limit=-3)[-1500:]
            return default

    def _overridden(self, name):
        return getattr(type(self.s), name, None) is not getattr(IStrategy, name, None)

    # ------------------------------------------------------------------ ROI
    def roi_entry(self, dur_min: int):
        cand = [(k, v) for k, v in self.roi if k <= dur_min]
        return cand[-1] if cand else (None, None)

    # ------------------------------------------------------------------ stops
    def _stoploss_check(self, t: Trade, now, rate, low, high, after_fill=False):
        """moves the stop (custom / trailing, with the candle's favourable extreme) and returns a stop exit or None"""
        s = self.s
        bound = low if t.is_short else high
        bound_profit = t.calc_profit_ratio(bound)
        dir_ok = (t.stop_loss > (high or rate)) if t.is_short else (t.stop_loss < (low or rate))
        stop_value = s.stoploss
        level_before = t.stop_loss
        if s.use_custom_stoploss and dir_ok:
            v = self._safe("custom_stoploss", s.custom_stoploss, None, pair=t.pair, trade=t, current_time=now,
                           current_rate=bound, current_profit=bound_profit, after_fill=after_fill)
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                if v == 0:
                    v = 1e-9
                t.adjust_stop_loss(bound, v, allow_refresh=after_fill)
        if s.trailing_stop and dir_ok:
            offset = s.trailing_stop_positive_offset or 0.0
            if not (s.trailing_only_offset_is_reached and bound_profit < offset):
                if s.trailing_stop_positive is not None and bound_profit > offset:
                    stop_value = s.trailing_stop_positive
                t.adjust_stop_loss(bound, stop_value)
        if self.trail_next and not after_fill:   # [MINUTE-EXITS] the level in force when this fine candle began
            hit = (level_before <= (high or rate)) if t.is_short else (level_before >= (low or rate))
            self.hit_level = level_before if hit else None
        else:
            hit = (t.stop_loss <= (high or rate)) if t.is_short else (t.stop_loss >= (low or rate))
        if hit:
            kind = ExitType.STOP_LOSS
            level = self.hit_level if self.trail_next and self.hit_level is not None else t.stop_loss
            if t.initial_stop_loss != level and (s.trailing_stop or s.use_custom_stoploss):
                kind = ExitType.TRAILING_STOP_LOSS
            return ExitCheckTuple(kind)
        return None

    def should_exit(self, t: Trade, now, rate, enter, exit_, low, high):
        s = self.s
        exits = []
        profit = t.calc_profit_ratio(rate)
        best = (low if t.is_short else high)
        profit_best = t.calc_profit_ratio(best)
        t.adjust_min_max_rates(high, low)
        stop = self._stoploss_check(t, now, rate, low, high)
        dur = int((now - t.open_date).total_seconds() // 60)
        roi_hit = False
        if not (enter and s.ignore_roi_if_entry_signal):
            _, roi = self.roi_entry(dur)
            roi_hit = roi is not None and profit_best > roi
        if s.use_exit_signal:
            sig = None
            if exit_ and not enter:
                sig = ExitCheckTuple(ExitType.EXIT_SIGNAL)
            elif self._overridden("custom_exit") or self._overridden("custom_sell"):
                r = self._safe("custom_exit", s.custom_exit, None, pair=t.pair, trade=t, current_time=now,
                               current_rate=rate, current_profit=profit)
                if r:
                    sig = ExitCheckTuple(ExitType.CUSTOM_EXIT, r if isinstance(r, str) else "custom_exit")
            if sig is not None and (sig.exit_type == ExitType.CUSTOM_EXIT or not s.exit_profit_only
                                    or profit > (s.exit_profit_offset or 0.0)):
                exits.append(sig)
        if stop is not None and stop.exit_type == ExitType.STOP_LOSS:
            exits.append(stop)
        if roi_hit and not (stop is not None and stop.exit_type == ExitType.STOP_LOSS):
            exits.append(ExitCheckTuple(ExitType.ROI))
        if stop is not None and stop.exit_type == ExitType.TRAILING_STOP_LOSS:
            exits.append(stop)
        return exits

    def close_rate(self, t: Trade, ex: ExitCheckTuple, o, h, l_, dur):
        s = self.s
        sgn = -1 if t.is_short else 1
        if ex.exit_type in (ExitType.STOP_LOSS, ExitType.TRAILING_STOP_LOSS):
            stop = t.stop_loss
            if self.trail_next and self.hit_level is not None:   # [MINUTE-EXITS]
                return max(o, self.hit_level) if t.is_short else min(o, self.hit_level)
            if (t.is_short and stop < l_) or (not t.is_short and stop > h):
                return o
            if ex.exit_type == ExitType.TRAILING_STOP_LOSS and dur == 0:
                if (not s.use_custom_stoploss and s.trailing_stop and s.trailing_only_offset_is_reached
                        and s.trailing_stop_positive_offset is not None and s.trailing_stop_positive):
                    r = o * (1 + sgn * abs(s.trailing_stop_positive_offset) - sgn * abs(s.trailing_stop_positive))
                else:
                    r = o * (1 - sgn * abs(t.stop_loss_pct or 0.0))
                return min(h, r) if t.is_short else max(l_, r)
            return stop
        if ex.exit_type == ExitType.ROI:
            k, roi = self.roi_entry(dur)
            if roi is None:
                return o
            if roi == -1 and k % self.step_min == 0:
                return o
            roi_rate = t.open_rate * roi
            open_fee = sgn * t.open_rate * (1 + sgn * t.fee_open)
            r = -(roi_rate + open_fee) / (t.fee_close - sgn * 1)
            new_roi = (o < r) if t.is_short else (o > r)
            if dur > 0 and dur == k and k % self.step_min == 0 and new_roi:
                return o
            return min(max(r, l_), h)
        return o

    # ------------------------------------------------------------------ trades
    def _open(self, now, price, side, tag, stake):
        is_short = side == "short"
        amount = stake / price
        t = Trade(pair=self.pair, open_rate=price, amount=amount, stake_amount=stake, open_date=now, is_short=is_short,
                  fee_open=self.fee, fee_close=self.fee, enter_tag=tag, strategy=type(self.s).__name__,
                  timeframe=self.tf_min)
        t.orders.append(Order(t.entry_side, "sell" if is_short else "buy", price, amount, now, ft_pair=self.pair,
                              ft_order_tag=tag))
        t.adjust_stop_loss(price, self.s.stoploss, initial=True)
        LocalTrade.bt_trades_open.append(t)
        LocalTrade.bt_trades_open_pp[self.pair] = [t]
        self.trade = t
        self._safe("order_filled", self.s.order_filled, None, pair=self.pair, trade=t, order=t.orders[-1],
                   current_time=now)
        if self.s.use_custom_stoploss:
            self._stoploss_check(t, now, price, price, price, after_fill=True)
        return t

    def _close(self, t: Trade, now, rate, reason):
        t.orders.append(Order(t.exit_side, "buy" if t.is_short else "sell", rate, t.amount, now, ft_pair=self.pair))
        t.close_rate = rate
        t.close_date = now
        t.close_profit = t.calc_profit_ratio(rate)
        t.close_profit_abs = t.calc_profit(rate) + t.realized_profit
        t.exit_reason = reason
        t.is_open = False
        self.closed += t.calc_profit(rate)
        LocalTrade.bt_trades_open.remove(t)
        LocalTrade.bt_trades_open_pp[self.pair] = []
        LocalTrade.bt_trades.append(t)
        self.trades.append(t)
        self.trade = None
        self._safe("order_filled", self.s.order_filled, None, pair=self.pair, trade=t, order=t.orders[-1],
                   current_time=now)

    def _adjust(self, t: Trade, now, o, h, l_):
        s = self.s
        n_entries = t.nr_of_successful_entries
        profit = t.calc_profit_ratio(o)
        max_stake = max(0.0, self.stake - t.stake_amount)
        r = self._safe("adjust_trade_position", s.adjust_trade_position, None, trade=t, current_time=now,
                       current_rate=o, current_profit=profit, min_stake=10.0, max_stake=max_stake,
                       current_entry_rate=o, current_exit_rate=o, current_entry_profit=profit,
                       current_exit_profit=profit)
        stake = r[0] if isinstance(r, tuple) else r
        if stake is None or stake == 0 or (isinstance(stake, float) and math.isnan(stake)):
            return
        if stake > 0:
            if s.max_entry_position_adjustment > -1 and n_entries > s.max_entry_position_adjustment:
                return
            stake = min(stake, max_stake)
            if stake < 10.0:
                return
            amt = stake / o
            t.orders.append(Order(t.entry_side, "sell" if t.is_short else "buy", o, amt, now, ft_pair=self.pair))
            t.recalc_trade_from_orders()
        else:
            amt = min(t.amount, -stake / o)
            if amt >= t.amount * 0.999999:
                self._close(t, now, o, "partial_exit")
                return
            part = t.calc_profit(o, amt)
            t.realized_profit += part
            self.closed += part
            t.orders.append(Order(t.exit_side, "buy" if t.is_short else "sell", o, amt, now, ft_pair=self.pair))
            t.amount -= amt
            t.stake_amount = t.amount * t.open_rate

    def _fine_candles(self, dates: pd.Series):
        """[MINUTE-EXITS] (first fine candle of every coarse candle + the end, the fine candles as plain lists)"""
        d = self.detail
        ft = d["date"].to_numpy(dtype="datetime64[s]").astype(np.int64)
        ct = dates.to_numpy(dtype="datetime64[s]").astype(np.int64)
        first = np.searchsorted(ft, np.r_[ct, ct[-1] + self.tf_min * 60])
        return first.tolist(), tuple(d[c].to_numpy(float).tolist() for c in ("open", "high", "low")) + (ft.tolist(),)

    # ------------------------------------------------------------------ the run
    def run(self, df: pd.DataFrame):
        s = self.s
        n = len(df)
        start = int(getattr(s, "startup_candle_count", 0) or 0)
        sig = {}
        for col in ("enter_long", "exit_long", "enter_short", "exit_short"):
            v = pd.to_numeric(df[col], errors="coerce").fillna(0).to_numpy(dtype=float) if col in df else np.zeros(n)
            sig[col] = np.r_[0.0, v[:-1]] == 1
        etag = np.r_[[None], df["enter_tag"].to_numpy(dtype=object)[:-1]] if "enter_tag" in df else [None] * n
        xtag = np.r_[[None], df["exit_tag"].to_numpy(dtype=object)[:-1]] if "exit_tag" in df else [None] * n
        o_ = df["open"].to_numpy(float)
        h_ = df["high"].to_numpy(float)
        l_a = df["low"].to_numpy(float)
        c_ = df["close"].to_numpy(float)
        dates = [d.to_pydatetime() for d in df["date"]]
        can_short = bool(getattr(s, "can_short", False))
        use_loop_start = self._overridden("bot_loop_start")
        use_adjust = bool(getattr(s, "position_adjustment_enable", False)) and self._overridden("adjust_trade_position")
        use_entry_price = self._overridden("custom_entry_price")
        use_stake = self._overridden("custom_stake_amount")
        use_confirm_in = self._overridden("confirm_trade_entry")
        use_confirm_out = self._overridden("confirm_trade_exit")
        use_exit_price = self._overridden("custom_exit_price")
        equity = np.full(n, self.start_balance)
        fine = self._fine_candles(df["date"]) if self.detail is not None else None

        def try_exits(t, i, now, o, h, lo, enter, exit_):
            dur = int((now - t.open_date).total_seconds() // 60)
            for ex in self.should_exit(t, now, o, enter, exit_, lo, h):
                rate = self.close_rate(t, ex, o, h, lo, dur)
                reason = ex.exit_reason
                if ex.exit_type == ExitType.EXIT_SIGNAL and isinstance(xtag[i], str) and xtag[i]:
                    reason = xtag[i]
                if ex.exit_type in (ExitType.EXIT_SIGNAL, ExitType.CUSTOM_EXIT) and use_exit_price:
                    p = self._safe("custom_exit_price", s.custom_exit_price, rate, pair=self.pair, trade=t,
                                   current_time=now, proposed_rate=rate,
                                   current_profit=t.calc_profit_ratio(rate), exit_tag=reason)
                    if p is not None and p == p:
                        rate = min(max(float(p), lo), h)
                if use_confirm_out and not self._safe(
                        "confirm_trade_exit", s.confirm_trade_exit, True, pair=self.pair, trade=t,
                        order_type="limit", amount=t.amount, rate=rate, time_in_force="GTC", exit_reason=reason,
                        sell_reason=reason, current_time=now):
                    continue
                self._close(t, now, rate, reason)
                break

        for i in range(max(start, 1), n):
            now = dates[i]
            o, h, lo = o_[i], h_[i], l_a[i]
            PairLocks.now = now
            self.dp._set_dataframe_max_index(self.pair, i)
            if use_loop_start:
                self._safe("bot_loop_start", s.bot_loop_start, None, current_time=now)
            # entry
            if self.trade is None:
                el, xl = sig["enter_long"][i], sig["exit_long"][i]
                es, xs = (sig["enter_short"][i], sig["exit_short"][i]) if can_short else (False, False)
                side = "long" if (el and not xl and not es) else ("short" if (es and not xs and not el) else None)
                if side and not PairLocks.is_pair_locked(self.pair, now, side):
                    tag = etag[i] if isinstance(etag[i], str) and etag[i] else None
                    price = o
                    if use_entry_price:
                        p = self._safe("custom_entry_price", s.custom_entry_price, o, pair=self.pair, trade=None,
                                       current_time=now, proposed_rate=o, entry_tag=tag, side=side)
                        if p is not None and p == p and p != o:
                            price = p if lo <= p <= h else None
                    stake = self.stake
                    if use_stake and price:
                        v = self._safe("custom_stake_amount", s.custom_stake_amount, stake, pair=self.pair,
                                       current_time=now, current_rate=price, proposed_stake=stake, min_stake=10.0,
                                       max_stake=self.stake, leverage=1.0, entry_tag=tag, side=side)
                        stake = min(float(v), self.stake) if v is not None and v == v else stake
                    ok = bool(price) and stake >= 10.0
                    if ok and use_confirm_in:
                        ok = bool(self._safe("confirm_trade_entry", s.confirm_trade_entry, True, pair=self.pair,
                                             order_type="limit", amount=stake / price, rate=price, time_in_force="GTC",
                                             current_time=now, entry_tag=tag, side=side))
                    if ok:
                        self._open(now, price, side, tag, stake)
                    else:
                        self.entries_refused += 1
            t = self.trade
            if t is not None:
                if use_adjust:
                    self._adjust(t, now, o, h, lo)
                    t = self.trade
            if t is not None:
                enter = sig["enter_short"][i] if t.is_short else sig["enter_long"][i]
                exit_ = sig["exit_short"][i] if t.is_short else sig["exit_long"][i]
                if fine is None or fine[0][i] == fine[0][i + 1]:   # no fine candle inside candle i: candle i itself
                    try_exits(t, i, now, o, h, lo, bool(enter), bool(exit_))
                else:   # [MINUTE-EXITS]
                    first, (f_o, f_h, f_l, f_t) = fine[0][i], fine[1]
                    for k in range(first, fine[0][i + 1]):
                        try_exits(t, i, datetime.fromtimestamp(f_t[k], timezone.utc), f_o[k], f_h[k], f_l[k],
                                  bool(enter), bool(exit_) and k == first)
                        if self.trade is None:
                            break
            t = self.trade
            worst = 0.0
            if t is not None:
                worst = t.calc_profit(h if t.is_short else lo) + t.realized_profit
            equity[i] = self.start_balance + self.closed + worst
        if self.trade is not None:
            self._close(self.trade, dates[-1], c_[-1], "force_exit")
            equity[-1] = self.start_balance + self.closed
        return equity


def _tf_minutes(tf: str) -> int:
    from freqtrade.exchange import timeframe_to_minutes
    try:
        return timeframe_to_minutes(tf)
    except Exception:
        return 5


def analyze(strategy: IStrategy, df: pd.DataFrame, pair: str) -> pd.DataFrame:
    """indicators + signals; the frame must keep its length, last date and last close (freqtrade's check)"""
    n, last_date, last_close = len(df), df["date"].iloc[-1], df["close"].iloc[-1]
    out = strategy.ft_advise(df.copy(), {"pair": pair, "timeframe": strategy.timeframe})
    if not getattr(strategy, "disable_dataframe_checks", False):
        if len(out) != n:
            raise StrategyError(f"Dataframe returned from strategy has mismatching length ({len(out)} != {n})")
        if out["date"].iloc[-1] != last_date or float(out["close"].iloc[-1]) != float(last_close):
            raise StrategyError("Dataframe returned from strategy has mismatching last date / last close")
    return out.reset_index(drop=True)
