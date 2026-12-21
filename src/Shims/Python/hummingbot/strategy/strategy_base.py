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
"""StrategyBase: a time iterator that listens to the market events of its connectors, places orders through them
and keeps its own order tracker. Each event is passed to the matching c_did_* hook; completed, failed, cancelled
and expired orders also leave the tracker."""
import logging
from decimal import Decimal
from typing import List

import pandas as pd

from hummingbot.connector.derivative_base import DerivativeBase
from hummingbot.core.data_type.common import OrderType, PositionAction
from hummingbot.core.data_type.trade import Trade
from hummingbot.core.event.event_listener import EventListener
from hummingbot.core.event.events import AccountEvent, MarketEvent, OrderFilledEvent
from hummingbot.core.network_iterator import NetworkStatus
from hummingbot.core.time_iterator import TimeIterator
from hummingbot.strategy.market_trading_pair_tuple import MarketTradingPairTuple
from hummingbot.strategy.order_tracker import OrderTracker

NaN = float("nan")
s_decimal_nan = Decimal("NaN")
s_decimal_0 = Decimal("0")


class BaseStrategyEventListener(EventListener):
    HOOKS = ()

    def __init__(self, owner):
        super().__init__()
        self._owner = owner

    def c_call(self, arg):
        for hook in self.HOOKS:
            getattr(self._owner, hook)(arg)


def _listener(name: str, *hooks: str):
    return type(name, (BaseStrategyEventListener,), {"HOOKS": hooks})


BuyOrderCompletedListener = _listener("BuyOrderCompletedListener", "c_did_complete_buy_order",
                                      "c_did_complete_buy_order_tracker")
SellOrderCompletedListener = _listener("SellOrderCompletedListener", "c_did_complete_sell_order",
                                       "c_did_complete_sell_order_tracker")
FundingPaymentCompletedListener = _listener("FundingPaymentCompletedListener", "c_did_complete_funding_payment")
PositionModeChangeSuccessListener = _listener("PositionModeChangeSuccessListener",
                                              "c_did_change_position_mode_succeed")
PositionModeChangeFailureListener = _listener("PositionModeChangeFailureListener", "c_did_change_position_mode_fail")
OrderFilledListener = _listener("OrderFilledListener", "c_did_fill_order")
OrderFailedListener = _listener("OrderFailedListener", "c_did_fail_order", "c_did_fail_order_tracker")
OrderCancelledListener = _listener("OrderCancelledListener", "c_did_cancel_order", "c_did_cancel_order_tracker")
OrderExpiredListener = _listener("OrderExpiredListener", "c_did_expire_order", "c_did_expire_order_tracker")
BuyOrderCreatedListener = _listener("BuyOrderCreatedListener", "c_did_create_buy_order")
SellOrderCreatedListener = _listener("SellOrderCreatedListener", "c_did_create_sell_order")
RangePositionLiquidityAddedListener = _listener("RangePositionLiquidityAddedListener", "c_did_add_liquidity")
RangePositionLiquidityRemovedListener = _listener("RangePositionLiquidityRemovedListener", "c_did_remove_liquidity")
RangePositionUpdateListener = _listener("RangePositionUpdateListener", "c_did_update_lp_order")
RangePositionUpdateFailureListener = _listener("RangePositionUpdateFailureListener", "c_did_fail_lp_update")
RangePositionFeeCollectedListener = _listener("RangePositionFeeCollectedListener", "c_did_collect_fee")
RangePositionClosedListener = _listener("RangePositionClosedListener", "c_did_close_position")


class StrategyBase(TimeIterator):
    BUY_ORDER_COMPLETED_EVENT_TAG = MarketEvent.BuyOrderCompleted.value
    SELL_ORDER_COMPLETED_EVENT_TAG = MarketEvent.SellOrderCompleted.value
    FUNDING_PAYMENT_COMPLETED_EVENT_TAG = MarketEvent.FundingPaymentCompleted.value
    POSITION_MODE_CHANGE_SUCCEEDED_EVENT_TAG = AccountEvent.PositionModeChangeSucceeded.value
    POSITION_MODE_CHANGE_FAILED_EVENT_TAG = AccountEvent.PositionModeChangeFailed.value
    ORDER_FILLED_EVENT_TAG = MarketEvent.OrderFilled.value
    ORDER_CANCELED_EVENT_TAG = MarketEvent.OrderCancelled.value
    ORDER_EXPIRED_EVENT_TAG = MarketEvent.OrderExpired.value
    ORDER_FAILURE_EVENT_TAG = MarketEvent.OrderFailure.value
    BUY_ORDER_CREATED_EVENT_TAG = MarketEvent.BuyOrderCreated.value
    SELL_ORDER_CREATED_EVENT_TAG = MarketEvent.SellOrderCreated.value
    RANGE_POSITION_LIQUIDITY_ADDED_EVENT_TAG = MarketEvent.RangePositionLiquidityAdded.value
    RANGE_POSITION_LIQUIDITY_REMOVED_EVENT_TAG = MarketEvent.RangePositionLiquidityRemoved.value
    RANGE_POSITION_UPDATE_EVENT_TAG = MarketEvent.RangePositionUpdate.value
    RANGE_POSITION_UPDATE_FAILURE_EVENT_TAG = MarketEvent.RangePositionUpdateFailure.value
    RANGE_POSITION_FEE_COLLECTED_EVENT_TAG = MarketEvent.RangePositionFeeCollected.value
    RANGE_POSITION_CLOSED_EVENT_TAG = MarketEvent.RangePositionClosed.value

    @classmethod
    def logger(cls) -> logging.Logger:
        raise NotImplementedError

    def __init__(self):
        super().__init__()
        self._sb_markets = set()
        self._sb_create_buy_order_listener = BuyOrderCreatedListener(self)
        self._sb_create_sell_order_listener = SellOrderCreatedListener(self)
        self._sb_fill_order_listener = OrderFilledListener(self)
        self._sb_fail_order_listener = OrderFailedListener(self)
        self._sb_cancel_order_listener = OrderCancelledListener(self)
        self._sb_expire_order_listener = OrderExpiredListener(self)
        self._sb_complete_buy_order_listener = BuyOrderCompletedListener(self)
        self._sb_complete_sell_order_listener = SellOrderCompletedListener(self)
        self._sb_complete_funding_payment_listener = FundingPaymentCompletedListener(self)
        self._sb_position_mode_change_success_listener = PositionModeChangeSuccessListener(self)
        self._sb_position_mode_change_failure_listener = PositionModeChangeFailureListener(self)
        self._sb_range_position_liquidity_added_listener = RangePositionLiquidityAddedListener(self)
        self._sb_range_position_liquidity_removed_listener = RangePositionLiquidityRemovedListener(self)
        self._sb_range_position_update_listener = RangePositionUpdateListener(self)
        self._sb_range_position_update_failure_listener = RangePositionUpdateFailureListener(self)
        self._sb_range_position_fee_collected_listener = RangePositionFeeCollectedListener(self)
        self._sb_range_position_closed_listener = RangePositionClosedListener(self)
        self._sb_delegate_lock = False
        self._sb_order_tracker = OrderTracker()

    def _event_pairs(self):
        return ((self.BUY_ORDER_CREATED_EVENT_TAG, self._sb_create_buy_order_listener),
                (self.SELL_ORDER_CREATED_EVENT_TAG, self._sb_create_sell_order_listener),
                (self.ORDER_FILLED_EVENT_TAG, self._sb_fill_order_listener),
                (self.ORDER_FAILURE_EVENT_TAG, self._sb_fail_order_listener),
                (self.ORDER_CANCELED_EVENT_TAG, self._sb_cancel_order_listener),
                (self.ORDER_EXPIRED_EVENT_TAG, self._sb_expire_order_listener),
                (self.BUY_ORDER_COMPLETED_EVENT_TAG, self._sb_complete_buy_order_listener),
                (self.SELL_ORDER_COMPLETED_EVENT_TAG, self._sb_complete_sell_order_listener),
                (self.FUNDING_PAYMENT_COMPLETED_EVENT_TAG, self._sb_complete_funding_payment_listener),
                (self.POSITION_MODE_CHANGE_SUCCEEDED_EVENT_TAG, self._sb_position_mode_change_success_listener),
                (self.POSITION_MODE_CHANGE_FAILED_EVENT_TAG, self._sb_position_mode_change_failure_listener),
                (self.RANGE_POSITION_LIQUIDITY_ADDED_EVENT_TAG, self._sb_range_position_liquidity_added_listener),
                (self.RANGE_POSITION_LIQUIDITY_REMOVED_EVENT_TAG,
                 self._sb_range_position_liquidity_removed_listener),
                (self.RANGE_POSITION_UPDATE_EVENT_TAG, self._sb_range_position_update_listener),
                (self.RANGE_POSITION_UPDATE_FAILURE_EVENT_TAG, self._sb_range_position_update_failure_listener),
                (self.RANGE_POSITION_FEE_COLLECTED_EVENT_TAG, self._sb_range_position_fee_collected_listener),
                (self.RANGE_POSITION_CLOSED_EVENT_TAG, self._sb_range_position_closed_listener))

    def init_params(self, *args, **kwargs):
        raise NotImplementedError

    @property
    def active_markets(self) -> List:
        return list(self._sb_markets)

    @property
    def order_tracker(self) -> OrderTracker:
        return self._sb_order_tracker

    def format_status(self):
        raise NotImplementedError

    def log_with_clock(self, log_level: int, msg: str, **kwargs):
        clock_timestamp = pd.Timestamp(self._current_timestamp, unit="s", tz="UTC")
        self.logger().log(log_level, f"{msg} [clock={str(clock_timestamp)}]", **kwargs)

    @property
    def trades(self) -> List[Trade]:
        """the fills of all markets from their event logs, by time"""
        past = []
        for market in self.active_markets:
            for e in market.event_logs:
                if isinstance(e, OrderFilledEvent):
                    past.append(Trade(e.trading_pair, e.trade_type, e.price, e.amount, e.order_type,
                                      market.display_name, e.timestamp, e.trade_fee))
        return sorted(past, key=lambda t: t.timestamp)

    def market_status_data_frame(self, market_trading_pair_tuples: List[MarketTradingPairTuple]) -> pd.DataFrame:
        try:
            data = []
            for mtp in market_trading_pair_tuples:
                market, trading_pair, base_asset, quote_asset = mtp
                bid = market.get_price(trading_pair, False)
                ask = market.get_price(trading_pair, True)
                mid = (bid + ask) / 2
                data.append([market.display_name, trading_pair, float(bid), float(ask), float(mid)])
            return pd.DataFrame(data=data, columns=["Exchange", "Market", "Best Bid Price", "Best Ask Price",
                                                    "Mid Price"])
        except Exception:
            self.logger().error("Error formatting market stats.", exc_info=True)

    def wallet_balance_data_frame(self, market_trading_pair_tuples: List[MarketTradingPairTuple]) -> pd.DataFrame:
        try:
            data = []
            for mtp in market_trading_pair_tuples:
                market, trading_pair, base_asset, quote_asset = mtp
                base_balance = float(market.get_balance(base_asset))
                quote_balance = float(market.get_balance(quote_asset))
                available_base = float(market.get_available_balance(base_asset))
                available_quote = float(market.get_available_balance(quote_asset))
                data.extend([[market.display_name, base_asset, base_balance, available_base],
                             [market.display_name, quote_asset, quote_balance, available_quote]])
            return pd.DataFrame(data=data, columns=["Exchange", "Asset", "Total Balance", "Available Balance"])
        except Exception:
            self.logger().error("Error formatting wallet balance stats.", exc_info=True)

    def balance_warning(self, market_trading_pair_tuples: List[MarketTradingPairTuple]) -> List[str]:
        lines = []
        for mtp in market_trading_pair_tuples:
            base_balance = float(mtp.market.get_balance(mtp.base_asset))
            quote_balance = float(mtp.market.get_balance(mtp.quote_asset))
            if base_balance <= Decimal("0.0001") and not isinstance(mtp.market, DerivativeBase):
                lines.append(f"  {mtp.market.name} market {mtp.base_asset} balance is too low. Cannot place order.")
            if quote_balance <= Decimal("0.0001"):
                lines.append(f"  {mtp.market.name} market {mtp.quote_asset} balance is too low. Cannot place order.")
        return lines

    def network_warning(self, market_trading_pair_tuples: List[MarketTradingPairTuple]) -> List[str]:
        lines = []
        if not all([mtp.market.network_status is NetworkStatus.CONNECTED for mtp in market_trading_pair_tuples]):
            pairs = " // ".join([mtp.trading_pair for mtp in market_trading_pair_tuples])
            lines.extend([f"  Markets are offline for the {pairs} pair. Continued trading "
                          f"with these markets may be dangerous.", ""])
        return lines

    def c_start(self, clock, timestamp: float):
        TimeIterator.c_start(self, clock, timestamp)
        self._sb_order_tracker.c_start(clock, timestamp)

    def c_tick(self, timestamp: float):
        TimeIterator.c_tick(self, timestamp)
        self._sb_order_tracker.c_tick(timestamp)

    def c_stop(self, clock):
        TimeIterator.c_stop(self, clock)
        self._sb_order_tracker.c_stop(clock)
        self.c_remove_markets(list(self._sb_markets))

    def c_add_markets(self, markets: list):
        for market in markets:
            for tag, listener in self._event_pairs():
                market.c_add_listener(tag, listener)
            self._sb_markets.add(market)

    def add_markets(self, markets: List):
        if not isinstance(markets, list):
            raise TypeError(f"Argument 'markets' has incorrect type (expected list, got {type(markets).__name__})")
        self.c_add_markets(markets)

    def c_remove_markets(self, markets: list):
        for market in markets:
            if market not in self._sb_markets:
                continue
            for tag, listener in self._event_pairs():
                market.c_remove_listener(tag, listener)
            self._sb_markets.remove(market)

    def remove_markets(self, markets: List):
        if not isinstance(markets, list):
            raise TypeError(f"Argument 'markets' has incorrect type (expected list, got {type(markets).__name__})")
        self.c_remove_markets(markets)

    def c_sum_flat_fees(self, quote_asset: str, flat_fees: list):
        total = s_decimal_0
        for currency, amount in flat_fees:
            if currency == quote_asset:
                total += amount
            else:
                raise Exception("Flat fee in other token than quote asset is not supported.")
        return total

    def cum_flat_fees(self, quote_asset: str, flat_fees: List):
        return self.c_sum_flat_fees(quote_asset, flat_fees)

    # hooks a subclass fills in
    def c_did_create_buy_order(self, order_created_event):
        pass

    def c_did_create_sell_order(self, order_created_event):
        pass

    def c_did_fill_order(self, order_filled_event):
        pass

    def c_did_fail_order(self, order_failed_event):
        pass

    def c_did_cancel_order(self, cancelled_event):
        pass

    def c_did_expire_order(self, expired_event):
        pass

    def c_did_complete_buy_order(self, order_completed_event):
        pass

    def c_did_complete_sell_order(self, order_completed_event):
        pass

    def c_did_complete_funding_payment(self, funding_payment_completed_event):
        pass

    def c_did_change_position_mode_succeed(self, position_mode_changed_event):
        pass

    def c_did_change_position_mode_fail(self, position_mode_changed_event):
        pass

    def c_did_add_liquidity(self, add_liquidity_event):
        pass

    def c_did_remove_liquidity(self, remove_liquidity_event):
        pass

    def c_did_update_lp_order(self, update_lp_event):
        pass

    def c_did_fail_lp_update(self, fail_lp_update_event):
        pass

    def c_did_collect_fee(self, collect_fee_event):
        pass

    def c_did_close_position(self, closed_event):
        pass

    # tracker upkeep
    def c_did_fail_order_tracker(self, order_failed_event):
        order_id = order_failed_event.order_id
        order_type = order_failed_event.order_type
        market_pair = self._sb_order_tracker.c_get_market_pair_from_order_id(order_id)
        if order_type.is_limit_type():
            self.c_stop_tracking_limit_order(market_pair, order_id)
        elif order_type == OrderType.MARKET:
            self.c_stop_tracking_market_order(market_pair, order_id)

    def c_did_cancel_order_tracker(self, order_cancelled_event):
        order_id = order_cancelled_event.order_id
        market_pair = self._sb_order_tracker.c_get_market_pair_from_order_id(order_id)
        self.c_stop_tracking_limit_order(market_pair, order_id)

    def c_did_expire_order_tracker(self, order_expired_event):
        self.c_did_cancel_order_tracker(order_expired_event)

    def c_did_complete_buy_order_tracker(self, order_completed_event):
        order_id = order_completed_event.order_id
        market_pair = self._sb_order_tracker.c_get_market_pair_from_order_id(order_id)
        order_type = order_completed_event.order_type
        if market_pair is not None:
            if order_type.is_limit_type():
                self.c_stop_tracking_limit_order(market_pair, order_id)
            elif order_type == OrderType.MARKET:
                self.c_stop_tracking_market_order(market_pair, order_id)

    def c_did_complete_sell_order_tracker(self, order_completed_event):
        self.c_did_complete_buy_order_tracker(order_completed_event)

    # orders
    def buy_with_specific_market(self, market_trading_pair_tuple, amount, order_type=OrderType.MARKET,
                                 price=s_decimal_nan, expiration_seconds=NaN, position_action=PositionAction.OPEN):
        return self.c_buy_with_specific_market(market_trading_pair_tuple, amount, order_type, price,
                                               expiration_seconds, position_action)

    def _place_order(self, is_buy: bool, mtp, amount, order_type, price, expiration_seconds, position_action):
        if self._sb_delegate_lock:
            raise RuntimeError("Delegates are not allowed to execute orders directly.")
        if not (isinstance(amount, Decimal) and isinstance(price, Decimal)):
            raise TypeError("price and amount must be Decimal objects.")
        kwargs = {"expiration_ts": self._current_timestamp + float(expiration_seconds),
                  "position_action": position_action}
        market = mtp.market
        if market not in self._sb_markets:
            side = "buy" if is_buy else "sell"
            raise ValueError(f"Market object for {side} order is not in the whitelisted markets set.")
        if is_buy:
            order_id = market.c_buy(mtp.trading_pair, amount=amount, order_type=order_type, price=price,
                                    kwargs=kwargs)
        else:
            order_id = market.c_sell(mtp.trading_pair, amount, order_type=order_type, price=price, kwargs=kwargs)
        if order_type.is_limit_type():
            self.c_start_tracking_limit_order(mtp, order_id, is_buy, price, amount)
        elif order_type == OrderType.MARKET:
            self.c_start_tracking_market_order(mtp, order_id, is_buy, amount)
        return order_id

    def c_buy_with_specific_market(self, market_trading_pair_tuple, amount, order_type=OrderType.MARKET,
                                   price=s_decimal_nan, expiration_seconds=NaN,
                                   position_action=PositionAction.OPEN):
        return self._place_order(True, market_trading_pair_tuple, amount, order_type, price, expiration_seconds,
                                 position_action)

    def sell_with_specific_market(self, market_trading_pair_tuple, amount, order_type=OrderType.MARKET,
                                  price=s_decimal_nan, expiration_seconds=NaN, position_action=PositionAction.OPEN):
        return self.c_sell_with_specific_market(market_trading_pair_tuple, amount, order_type, price,
                                                expiration_seconds, position_action)

    def c_sell_with_specific_market(self, market_trading_pair_tuple, amount, order_type=OrderType.MARKET,
                                    price=s_decimal_nan, expiration_seconds=NaN,
                                    position_action=PositionAction.OPEN):
        return self._place_order(False, market_trading_pair_tuple, amount, order_type, price, expiration_seconds,
                                 position_action)

    def c_cancel_order(self, market_trading_pair_tuple, order_id: str):
        market = market_trading_pair_tuple.market
        if self._sb_order_tracker.c_check_and_track_cancel(order_id):
            self.log_with_clock(logging.INFO,
                                f"({market_trading_pair_tuple.trading_pair}) Canceling the limit order {order_id}.")
            market.c_cancel(market_trading_pair_tuple.trading_pair, order_id)

    def cancel_order(self, market_trading_pair_tuple: MarketTradingPairTuple, order_id: str):
        self.c_cancel_order(market_trading_pair_tuple, order_id)

    def c_start_tracking_limit_order(self, market_pair, order_id: str, is_buy: bool, price, quantity):
        self._sb_order_tracker.c_start_tracking_limit_order(market_pair, order_id, is_buy, price, quantity)

    def start_tracking_limit_order(self, market_pair, order_id: str, is_buy: bool, price: Decimal,
                                   quantity: Decimal):
        self.c_start_tracking_limit_order(market_pair, order_id, is_buy, price, quantity)

    def c_stop_tracking_limit_order(self, market_pair, order_id: str):
        self._sb_order_tracker.c_stop_tracking_limit_order(market_pair, order_id)

    def stop_tracking_limit_order(self, market_pair, order_id: str):
        self.c_stop_tracking_limit_order(market_pair, order_id)

    def c_start_tracking_market_order(self, market_pair, order_id: str, is_buy: bool, quantity):
        self._sb_order_tracker.c_start_tracking_market_order(market_pair, order_id, is_buy, quantity)

    def start_tracking_market_order(self, market_pair, order_id: str, is_buy: bool, quantity: Decimal):
        self.c_start_tracking_market_order(market_pair, order_id, is_buy, quantity)

    def c_stop_tracking_market_order(self, market_pair, order_id: str):
        self._sb_order_tracker.c_stop_tracking_market_order(market_pair, order_id)

    def stop_tracking_market_order(self, market_pair, order_id: str):
        self.c_stop_tracking_market_order(market_pair, order_id)

    def c_track_restored_orders(self, market_pair):
        restored = []
        for order in list(market_pair.market.limit_orders):
            restored.append(order.client_order_id)
            self.c_start_tracking_limit_order(market_pair, order.client_order_id, order.is_buy, order.price,
                                              order.quantity)
        return restored

    def track_restored_orders(self, market_pair: MarketTradingPairTuple):
        return self.c_track_restored_orders(market_pair)

    def notify_hb_app(self, msg: str):
        from hummingbot.client.hummingbot_application import HummingbotApplication
        HummingbotApplication.main_application().notify(msg)

    def notify_hb_app_with_timestamp(self, msg: str):
        timestamp = pd.Timestamp.fromtimestamp(self._current_timestamp)
        self.notify_hb_app(f"({timestamp}) {msg}")
