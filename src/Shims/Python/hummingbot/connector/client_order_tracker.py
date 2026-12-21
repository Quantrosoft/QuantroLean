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
"""ClientOrderTracker: the order book-keeping of hummingbot's live exchange connectors (active, recently closed and
lost orders). [HB-NO-CLIENT] QuantroLean's paper exchange keeps its own orders; this class keeps the book-keeping
part for connector code that names it. Turning exchange order and trade updates into strategy events belongs to a
live connector and is not modeled. Closed orders stay cached for MAX_CACHE_SIZE orders, without hummingbot's
wall-clock expiry after CACHED_ORDER_TTL seconds."""
import logging
from collections import OrderedDict, defaultdict
from itertools import chain
from typing import Dict, Optional

from hummingbot.core.data_type.in_flight_order import InFlightOrder


class ClientOrderTracker:
    MAX_CACHE_SIZE = 1000
    CACHED_ORDER_TTL = 30.0  # seconds
    TRADE_FILLS_WAIT_TIMEOUT = 5  # seconds
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, connector, lost_order_count_limit: int = 3) -> None:
        self._connector = connector
        self._lost_order_count_limit = lost_order_count_limit
        self._in_flight_orders: Dict[str, InFlightOrder] = {}
        self._cached_orders: "OrderedDict[str, InFlightOrder]" = OrderedDict()
        self._lost_orders: Dict[str, InFlightOrder] = {}
        self._order_tracking_task = None
        self._last_poll_timestamp: int = -1
        self._order_not_found_records: Dict[str, int] = defaultdict(lambda: 0)

    @property
    def active_orders(self) -> Dict[str, InFlightOrder]:
        return self._in_flight_orders

    @property
    def cached_orders(self) -> Dict[str, InFlightOrder]:
        return dict(self._cached_orders)

    @property
    def all_orders(self) -> Dict[str, InFlightOrder]:
        return {**self.active_orders, **self.cached_orders}

    @property
    def all_fillable_orders(self) -> Dict[str, InFlightOrder]:
        return {**self.active_orders, **self.cached_orders, **self.lost_orders}

    @property
    def all_fillable_orders_by_exchange_order_id(self) -> Dict[str, InFlightOrder]:
        return {o.exchange_order_id: o for o in chain(self.active_orders.values(), self.cached_orders.values(),
                                                       self.lost_orders.values())}

    @property
    def all_updatable_orders(self) -> Dict[str, InFlightOrder]:
        return {**self.active_orders, **self.lost_orders}

    @property
    def all_updatable_orders_by_exchange_order_id(self) -> Dict[str, InFlightOrder]:
        return {o.exchange_order_id: o for o in chain(self.active_orders.values(), self.lost_orders.values())}

    @property
    def current_timestamp(self) -> int:
        return self._connector.current_timestamp

    @property
    def lost_orders(self) -> Dict[str, InFlightOrder]:
        return dict(self._lost_orders)

    @property
    def lost_order_count_limit(self) -> int:
        return self._lost_order_count_limit

    @lost_order_count_limit.setter
    def lost_order_count_limit(self, value: int):
        self._lost_order_count_limit = value

    def start_tracking_order(self, order: InFlightOrder):
        self._in_flight_orders[order.client_order_id] = order

    def stop_tracking_order(self, client_order_id: str):
        if client_order_id in self._in_flight_orders:
            self._cached_orders[client_order_id] = self._in_flight_orders.pop(client_order_id)
            while len(self._cached_orders) > self.MAX_CACHE_SIZE:
                self._cached_orders.popitem(last=False)
            self._order_not_found_records.pop(client_order_id, None)

    def fetch_tracked_order(self, client_order_id: str) -> Optional[InFlightOrder]:
        return self._in_flight_orders.get(client_order_id, None)

    def fetch_cached_order(self, client_order_id: str) -> Optional[InFlightOrder]:
        return self._cached_orders.get(client_order_id, None)

    def fetch_order(self, client_order_id: Optional[str] = None,
                    exchange_order_id: Optional[str] = None) -> Optional[InFlightOrder]:
        orders = self.all_orders
        if client_order_id in orders:
            return orders[client_order_id]
        if exchange_order_id is not None:
            return next((o for o in orders.values() if o.exchange_order_id == exchange_order_id), None)
        return None

    def fetch_lost_order(self, client_order_id: Optional[str] = None,
                         exchange_order_id: Optional[str] = None) -> Optional[InFlightOrder]:
        if client_order_id in self._lost_orders:
            return self._lost_orders[client_order_id]
        if exchange_order_id is not None:
            return next((o for o in self._lost_orders.values() if o.exchange_order_id == exchange_order_id), None)
        return None

    def process_order_update(self, order_update):
        raise NotImplementedError("[HB-NO-CLIENT] exchange order updates of a live connector are not modeled")

    def process_trade_update(self, trade_update):
        raise NotImplementedError("[HB-NO-CLIENT] exchange trade updates of a live connector are not modeled")

    async def process_order_not_found(self, client_order_id: str):
        raise NotImplementedError("[HB-NO-CLIENT] exchange order lookups of a live connector are not modeled")
