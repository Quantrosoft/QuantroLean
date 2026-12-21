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
"""OrderTracker: the strategy's own record of the orders it placed. Limit orders also go to a shadow record kept
three minutes after they stop being tracked; a cancel counts as in flight for 60 s."""
from collections import OrderedDict, deque
from decimal import Decimal
from typing import Dict, List, Tuple

import pandas as pd

from hummingbot.core.data_type.limit_order import LimitOrder
from hummingbot.core.data_type.market_order import MarketOrder
from hummingbot.core.time_iterator import TimeIterator

NaN = float("nan")


class OrderTracker(TimeIterator):
    SHADOW_MAKER_ORDER_KEEP_ALIVE_DURATION = 60.0 * 3
    CANCEL_EXPIRY_DURATION = 60.0

    def __init__(self):
        super().__init__()
        self._tracked_limit_orders = {}
        self._tracked_market_orders = {}
        self._order_id_to_market_pair = {}
        self._shadow_tracked_limit_orders = {}
        self._shadow_order_id_to_market_pair = {}
        self._shadow_gc_requests = deque()
        self._in_flight_pending_created = set()
        self._in_flight_cancels = OrderedDict()

    def _live(self, orders_by_pair) -> List[Tuple[object, LimitOrder]]:
        return [(pair.market, o) for pair, orders in orders_by_pair.items() for o in orders.values()
                if not self.c_has_in_flight_cancel(o.client_order_id)]

    @property
    def active_limit_orders(self):
        return self._live(self._tracked_limit_orders)

    @property
    def shadow_limit_orders(self):
        return self._live(self._shadow_tracked_limit_orders)

    @property
    def market_pair_to_active_orders(self) -> Dict:
        return {pair: [o for o in orders.values() if not self.c_has_in_flight_cancel(o.client_order_id)]
                for pair, orders in self._tracked_limit_orders.items()}

    @property
    def active_bids(self):
        return [(m, o) for m, o in self.active_limit_orders if o.is_buy]

    @property
    def active_asks(self):
        return [(m, o) for m, o in self.active_limit_orders if not o.is_buy]

    @property
    def tracked_limit_orders(self):
        return [(pair[0], o) for pair, orders in self._tracked_limit_orders.items() for o in orders.values()]

    @property
    def tracked_limit_orders_map(self):
        return self._tracked_limit_orders

    @property
    def tracked_limit_orders_data_frame(self) -> pd.DataFrame:
        rows = [[pair.market.display_name, pair.trading_pair, oid, o.quantity,
                 pd.Timestamp(o.creation_timestamp / 1e6, unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M:%S")]
                for pair, orders in self._tracked_limit_orders.items() for oid, o in orders.items()]
        return pd.DataFrame(data=rows, columns=["market", "trading_pair", "order_id", "quantity", "timestamp"])

    @property
    def tracked_market_orders(self):
        return [(pair[0], o) for pair, orders in self._tracked_market_orders.items() for o in orders.values()]

    @property
    def tracked_market_orders_data_frame(self):
        rows = [[pair.market.display_name, pair.trading_pair, oid, o.amount,
                 pd.Timestamp(o.timestamp, unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M:%S")]
                for pair, orders in self._tracked_market_orders.items() for oid, o in orders.items()]
        return pd.DataFrame(data=rows, columns=["market", "trading_pair", "order_id", "quantity", "timestamp"])

    @property
    def in_flight_cancels(self) -> Dict[str, float]:
        return self._in_flight_cancels

    @property
    def in_flight_pending_created(self):
        return self._in_flight_pending_created

    def c_tick(self, timestamp: float):
        TimeIterator.c_tick(self, timestamp)
        self.c_check_and_cleanup_shadow_records()

    def c_get_limit_orders(self):
        return self._tracked_limit_orders

    def get_limit_orders(self):
        return self.c_get_limit_orders()

    def c_get_market_orders(self):
        return self._tracked_market_orders

    def get_market_orders(self):
        return self.c_get_market_orders()

    def c_get_shadow_limit_orders(self):
        return self._shadow_tracked_limit_orders

    def get_shadow_limit_orders(self):
        return self.c_get_shadow_limit_orders()

    def c_has_in_flight_cancel(self, order_id: str) -> bool:
        return bool(self._in_flight_cancels.get(order_id, NaN) + self.CANCEL_EXPIRY_DURATION > self._current_timestamp)

    def has_in_flight_cancel(self, order_id: str):
        return self.c_has_in_flight_cancel(order_id)

    def c_check_and_track_cancel(self, order_id: str) -> bool:
        """True (and the cancel is recorded) unless the order awaits its creation event or a cancel younger than
        60 s is in flight; older cancels are dropped first"""
        if order_id in self._in_flight_pending_created:
            return False
        stale = [k for k, ts in self._in_flight_cancels.items()
                 if ts < self._current_timestamp - self.CANCEL_EXPIRY_DURATION]
        for k in stale:
            del self._in_flight_cancels[k]
        if order_id in self.in_flight_cancels:
            return False
        self._in_flight_cancels[order_id] = self._current_timestamp
        return True

    def check_and_track_cancel(self, order_id: str) -> bool:
        return self.c_check_and_track_cancel(order_id)

    def c_get_market_pair_from_order_id(self, order_id: str):
        return self._order_id_to_market_pair.get(order_id)

    def get_market_pair_from_order_id(self, order_id: str):
        return self.c_get_market_pair_from_order_id(order_id)

    def c_get_shadow_market_pair_from_order_id(self, order_id: str):
        return self._shadow_order_id_to_market_pair.get(order_id)

    def get_shadow_market_pair_from_order_id(self, order_id: str):
        return self.c_get_shadow_market_pair_from_order_id(order_id)

    def c_get_limit_order(self, market_pair, order_id: str) -> LimitOrder:
        return self._tracked_limit_orders.get(market_pair, {}).get(order_id)

    def get_limit_order(self, market_pair, order_id: str) -> LimitOrder:
        return self.c_get_limit_order(market_pair, order_id)

    def c_get_market_order(self, market_pair, order_id: str):
        return self._tracked_market_orders.get(market_pair, {}).get(order_id)

    def get_market_order(self, market_pair, order_id: str) -> MarketOrder:
        return self.c_get_market_order(market_pair, order_id)

    def c_get_shadow_limit_order(self, order_id: str) -> LimitOrder:
        pair = self._shadow_order_id_to_market_pair.get(order_id)
        return self._shadow_tracked_limit_orders.get(pair, {}).get(order_id)

    def get_shadow_limit_order(self, order_id: str) -> LimitOrder:
        return self.c_get_shadow_limit_order(order_id)

    def c_start_tracking_limit_order(self, market_pair, order_id: str, is_buy: bool, price, quantity):
        if market_pair not in self._tracked_limit_orders:
            self._tracked_limit_orders[market_pair] = {}
        if market_pair not in self._shadow_tracked_limit_orders:
            self._shadow_tracked_limit_orders[market_pair] = {}
        order = LimitOrder(order_id, market_pair.trading_pair, bool(is_buy), market_pair.base_asset,
                           market_pair.quote_asset, price, quantity,
                           creation_timestamp=int(self._current_timestamp * 1e6))
        self._tracked_limit_orders[market_pair][order_id] = order
        self._shadow_tracked_limit_orders[market_pair][order_id] = order
        self._order_id_to_market_pair[order_id] = market_pair
        self._shadow_order_id_to_market_pair[order_id] = market_pair

    def start_tracking_limit_order(self, market_pair, order_id: str, is_buy: bool, price: Decimal,
                                   quantity: Decimal):
        return self.c_start_tracking_limit_order(market_pair, order_id, is_buy, price, quantity)

    def c_stop_tracking_limit_order(self, market_pair, order_id: str):
        if market_pair in self._tracked_limit_orders and order_id in self._tracked_limit_orders[market_pair]:
            del self._tracked_limit_orders[market_pair][order_id]
            if len(self._tracked_limit_orders[market_pair]) < 1:
                del self._tracked_limit_orders[market_pair]
            self._shadow_gc_requests.append((self._current_timestamp + self.SHADOW_MAKER_ORDER_KEEP_ALIVE_DURATION,
                                             market_pair, order_id))
        if order_id in self._order_id_to_market_pair:
            del self._order_id_to_market_pair[order_id]
        if order_id in self._in_flight_cancels:
            del self._in_flight_cancels[order_id]

    def stop_tracking_limit_order(self, market_pair, order_id: str):
        return self.c_stop_tracking_limit_order(market_pair, order_id)

    def c_start_tracking_market_order(self, market_pair, order_id: str, is_buy: bool, quantity):
        if market_pair not in self._tracked_market_orders:
            self._tracked_market_orders[market_pair] = {}
        self._tracked_market_orders[market_pair][order_id] = MarketOrder(
            order_id, market_pair.trading_pair, bool(is_buy), market_pair.base_asset, market_pair.quote_asset,
            float(quantity), self._current_timestamp)
        self._order_id_to_market_pair[order_id] = market_pair

    def start_tracking_market_order(self, market_pair, order_id: str, is_buy: bool, quantity: Decimal):
        return self.c_start_tracking_market_order(market_pair, order_id, is_buy, quantity)

    def c_stop_tracking_market_order(self, market_pair, order_id: str):
        if market_pair in self._tracked_market_orders and order_id in self._tracked_market_orders[market_pair]:
            del self._tracked_market_orders[market_pair][order_id]
            if len(self._tracked_market_orders[market_pair]) < 1:
                del self._tracked_market_orders[market_pair]
        if order_id in self._order_id_to_market_pair:
            del self._order_id_to_market_pair[order_id]

    def stop_tracking_market_order(self, market_pair, order_id: str):
        return self.c_stop_tracking_market_order(market_pair, order_id)

    def c_check_and_cleanup_shadow_records(self):
        now = self._current_timestamp
        while len(self._shadow_gc_requests) > 0 and self._shadow_gc_requests[0][0] < now:
            _, pair, order_id = self._shadow_gc_requests.popleft()
            if pair in self._shadow_tracked_limit_orders and order_id in self._shadow_tracked_limit_orders[pair]:
                del self._shadow_tracked_limit_orders[pair][order_id]
                if len(self._shadow_tracked_limit_orders[pair]) < 1:
                    del self._shadow_tracked_limit_orders[pair]
            if order_id in self._shadow_order_id_to_market_pair:
                del self._shadow_order_id_to_market_pair[order_id]

    def check_and_cleanup_shadow_records(self):
        self.c_check_and_cleanup_shadow_records()

    def c_add_create_order_pending(self, order_id: str):
        self.in_flight_pending_created.add(order_id)

    def add_create_order_pending(self, order_id: str):
        self.c_add_create_order_pending(order_id)

    def c_remove_create_order_pending(self, order_id: str):
        self._in_flight_pending_created.discard(order_id)

    def remove_create_order_pending(self, order_id: str):
        self.c_remove_create_order_pending(order_id)
