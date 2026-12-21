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
"""StrategyPyBase: the strategy base for Python strategies - start / stop / tick and every c_did_* hook call the
plain Python method of the same name (did_fill_order and so on)."""
from hummingbot.core.clock import Clock
from hummingbot.core.event.events import (  # noqa: F401  (re-exported for strategies)
    BuyOrderCompletedEvent,
    BuyOrderCreatedEvent,
    FundingPaymentCompletedEvent,
    MarketOrderFailureEvent,
    OrderCancelledEvent,
    OrderExpiredEvent,
    OrderFilledEvent,
    PositionModeChangeEvent,
    RangePositionClosedEvent,
    RangePositionFeeCollectedEvent,
    RangePositionLiquidityAddedEvent,
    RangePositionLiquidityRemovedEvent,
    RangePositionUpdateEvent,
    RangePositionUpdateFailureEvent,
    SellOrderCompletedEvent,
    SellOrderCreatedEvent,
)
from hummingbot.strategy.strategy_base import StrategyBase


class StrategyPyBase(StrategyBase):
    def __init__(self):
        super().__init__()

    def c_start(self, clock, timestamp: float):
        StrategyBase.c_start(self, clock, timestamp)
        self.start(clock, timestamp)

    def start(self, clock: Clock, timestamp: float):
        pass

    def c_stop(self, clock):
        StrategyBase.c_stop(self, clock)
        self.stop(clock)

    def stop(self, clock: Clock):
        pass

    def c_tick(self, timestamp: float):
        StrategyBase.c_tick(self, timestamp)
        self.tick(timestamp)

    def tick(self, timestamp: float):
        raise NotImplementedError

    def c_did_create_buy_order(self, order_created_event):
        self.did_create_buy_order(order_created_event)

    def did_create_buy_order(self, order_created_event):
        pass

    def c_did_create_sell_order(self, order_created_event):
        self.did_create_sell_order(order_created_event)

    def did_create_sell_order(self, order_created_event):
        pass

    def c_did_fill_order(self, order_filled_event):
        self.did_fill_order(order_filled_event)

    def did_fill_order(self, order_filled_event):
        pass

    def c_did_fail_order(self, order_failed_event):
        self.did_fail_order(order_failed_event)

    def did_fail_order(self, order_failed_event):
        pass

    def c_did_cancel_order(self, cancelled_event):
        self.did_cancel_order(cancelled_event)

    def did_cancel_order(self, cancelled_event):
        pass

    def c_did_expire_order(self, expired_event):
        self.did_expire_order(expired_event)

    def did_expire_order(self, expired_event):
        pass

    def c_did_complete_buy_order(self, order_completed_event):
        self.did_complete_buy_order(order_completed_event)

    def did_complete_buy_order(self, order_completed_event):
        pass

    def c_did_complete_sell_order(self, order_completed_event):
        self.did_complete_sell_order(order_completed_event)

    def did_complete_sell_order(self, order_completed_event):
        pass

    def c_did_complete_funding_payment(self, funding_payment_completed_event):
        self.did_complete_funding_payment(funding_payment_completed_event)

    def did_complete_funding_payment(self, funding_payment_completed_event):
        pass

    def c_did_change_position_mode_succeed(self, position_mode_changed_event):
        self.did_change_position_mode_succeed(position_mode_changed_event)

    def did_change_position_mode_succeed(self, position_mode_changed_event):
        pass

    def c_did_change_position_mode_fail(self, position_mode_changed_event):
        self.did_change_position_mode_fail(position_mode_changed_event)

    def did_change_position_mode_fail(self, position_mode_changed_event):
        pass

    def c_did_add_liquidity(self, add_liquidity_event):
        self.did_add_liquidity(add_liquidity_event)

    def did_add_liquidity(self, add_liquidity_event):
        pass

    def c_did_remove_liquidity(self, remove_liquidity_event):
        self.did_remove_liquidity(remove_liquidity_event)

    def did_remove_liquidity(self, remove_liquidity_event):
        pass

    def c_did_update_lp_order(self, update_lp_event):
        self.did_update_lp_order(update_lp_event)

    def did_update_lp_order(self, update_lp_event):
        pass

    def c_did_fail_lp_update(self, fail_lp_update_event):
        self.did_fail_lp_update(fail_lp_update_event)

    def did_fail_lp_update(self, fail_lp_update_event):
        pass

    def c_did_collect_fee(self, collect_fee_event):
        self.did_collect_fee(collect_fee_event)

    def did_collect_fee(self, collect_fee_event):
        pass

    def c_did_close_position(self, closed_position_event):
        self.did_close_position(closed_position_event)

    def did_close_position(self, closed_position_event):
        pass
