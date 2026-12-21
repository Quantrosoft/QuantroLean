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
"""ConnectorBase: what every connector offers a strategy - balances, prices, order placement, quantization - and
the market events it publishes. Each connector reports and keeps its own market events (an EventReporter and an
EventLogger listen to each of them, added before any other listener)."""
import asyncio
import time
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple, Union

from hummingbot.client.config.trade_fee_schema_loader import TradeFeeSchemaLoader
from hummingbot.connector.constants import s_decimal_0, s_decimal_NaN
from hummingbot.connector.in_flight_order_base import InFlightOrderBase
from hummingbot.connector.utils import TradeFillOrderDetails, split_hb_trading_pair
from hummingbot.core.data_type.cancellation_result import CancellationResult
from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.core.data_type.limit_order import LimitOrder
from hummingbot.core.data_type.market_order import MarketOrder
from hummingbot.core.event.event_logger import EventLogger
from hummingbot.core.event.event_reporter import EventReporter
from hummingbot.core.event.events import MarketEvent, OrderFilledEvent
from hummingbot.core.network_iterator import NetworkIterator
from hummingbot.core.utils.estimate_fee import estimate_fee

__all__ = ["ConnectorBase", "Dict", "List", "Optional", "Set", "Tuple", "Union", "TradeType", "OrderType"]


class ConnectorBase(NetworkIterator):
    MARKET_EVENTS = [
        MarketEvent.ReceivedAsset,
        MarketEvent.BuyOrderCompleted,
        MarketEvent.SellOrderCompleted,
        MarketEvent.WithdrawAsset,
        MarketEvent.OrderCancelled,
        MarketEvent.OrderFilled,
        MarketEvent.OrderExpired,
        MarketEvent.OrderFailure,
        MarketEvent.TransactionFailure,
        MarketEvent.BuyOrderCreated,
        MarketEvent.SellOrderCreated,
        MarketEvent.FundingPaymentCompleted,
        MarketEvent.RangePositionLiquidityAdded,
        MarketEvent.RangePositionLiquidityRemoved,
        MarketEvent.RangePositionUpdate,
        MarketEvent.RangePositionUpdateFailure,
        MarketEvent.RangePositionFeeCollected,
    ]

    def __init__(self, balance_asset_limit: Optional[Dict[str, Dict[str, Decimal]]] = None):
        super().__init__()
        self._event_reporter = EventReporter(event_source=self.display_name)
        self._event_logger = EventLogger(event_source=self.display_name)
        for event_tag in self.MARKET_EVENTS:
            self.c_add_listener(event_tag.value, self._event_reporter)
            self.c_add_listener(event_tag.value, self._event_logger)
        self._account_balances = {}
        self._account_available_balances = {}
        self._real_time_balance_update = True
        self._in_flight_orders_snapshot = {}
        self._in_flight_orders_snapshot_timestamp = 0.0
        self._current_trade_fills = set()
        self._exchange_order_ids = dict()
        self._trade_fee_schema = None
        self._balance_asset_limit: Dict[str, Dict[str, object]] = balance_asset_limit or dict()

    @property
    def real_time_balance_update(self) -> bool:
        return self._real_time_balance_update

    @real_time_balance_update.setter
    def real_time_balance_update(self, value: bool):
        self._real_time_balance_update = value

    @property
    def in_flight_orders_snapshot(self) -> Dict[str, InFlightOrderBase]:
        return self._in_flight_orders_snapshot

    @in_flight_orders_snapshot.setter
    def in_flight_orders_snapshot(self, value: Dict[str, InFlightOrderBase]):
        self._in_flight_orders_snapshot = value

    @property
    def in_flight_orders_snapshot_timestamp(self) -> float:
        return self._in_flight_orders_snapshot_timestamp

    @in_flight_orders_snapshot_timestamp.setter
    def in_flight_orders_snapshot_timestamp(self, value: float):
        self._in_flight_orders_snapshot_timestamp = value

    def estimate_fee_pct(self, is_maker: bool) -> Decimal:
        return estimate_fee(self.name, is_maker).percent

    @staticmethod
    def split_trading_pair(trading_pair: str) -> Tuple[str, str]:
        return split_hb_trading_pair(trading_pair)

    def in_flight_asset_balances(self, in_flight_orders: Dict[str, InFlightOrderBase]) -> Dict[str, Decimal]:
        """what open orders lock: a buy's outstanding value in quote plus the maker fee, a sell's outstanding base"""
        locked = {}
        if in_flight_orders is None:
            return locked
        for order in in_flight_orders.values():
            if order.is_done or order.is_failure or order.is_cancelled:
                continue
            outstanding = order.amount - order.executed_amount_base
            if order.trade_type is TradeType.BUY:
                value = outstanding * order.price
                locked.setdefault(order.quote_asset, s_decimal_0)
                value *= Decimal(1) + self.estimate_fee_pct(True)
                locked[order.quote_asset] += value
            else:
                locked.setdefault(order.base_asset, s_decimal_0)
                locked[order.base_asset] += outstanding
        return locked

    def order_filled_balances(self, starting_timestamp=0) -> Dict[str, Decimal]:
        """balance changes of the fills after starting_timestamp (without fees)"""
        fills = [e for e in self.event_logs if isinstance(e, OrderFilledEvent) and e.timestamp > starting_timestamp]
        balances = {}
        for event in fills:
            base, quote = event.trading_pair.split("-")[0], event.trading_pair.split("-")[1]
            if event.trade_type is TradeType.BUY:
                quote_value = Decimal("-1") * event.price * event.amount
                base_value = event.amount
            else:
                quote_value = event.price * event.amount
                base_value = Decimal("-1") * event.amount
            balances.setdefault(base, s_decimal_0)
            balances.setdefault(quote, s_decimal_0)
            balances[base] += base_value
            balances[quote] += quote_value
        return balances

    def get_exchange_limit_config(self, market: str) -> Dict[str, object]:
        limits = self._balance_asset_limit.get(market, {})
        return limits if limits is not None else {}

    @property
    def status_dict(self) -> Dict[str, bool]:
        raise NotImplementedError

    @property
    def display_name(self) -> str:
        return self.name

    @property
    def name(self) -> str:
        return self.__class__.__name__

    @property
    def event_logs(self) -> List[any]:
        return self._event_logger.event_log

    @property
    def ready(self) -> bool:
        raise NotImplementedError

    @property
    def in_flight_orders(self) -> Dict[str, InFlightOrderBase]:
        raise NotImplementedError

    @property
    def tracking_states(self) -> Dict[str, any]:
        return {}

    def restore_tracking_states(self, saved_states: Dict[str, any]):
        pass

    def tick(self, timestamp: float):
        pass

    def c_tick(self, timestamp: float):
        NetworkIterator.c_tick(self, timestamp)
        self.tick(timestamp)

    def c_start(self, clock, timestamp: float):
        self.start(clock=clock, timestamp=timestamp)

    def start(self, clock, timestamp: float):
        NetworkIterator.c_start(self, clock, timestamp)

    def c_stop(self, clock):
        NetworkIterator.c_stop(self, clock)

    async def cancel_all(self, timeout_seconds: float) -> List[CancellationResult]:
        raise NotImplementedError

    def buy(self, trading_pair: str, amount: Decimal, order_type: OrderType, price: Decimal, **kwargs) -> str:
        raise NotImplementedError

    def c_buy(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_NaN, kwargs={}):
        return self.buy(trading_pair, amount, order_type, price, **kwargs)

    def sell(self, trading_pair: str, amount: Decimal, order_type: OrderType, price: Decimal, **kwargs) -> str:
        raise NotImplementedError

    def c_sell(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_NaN, kwargs={}):
        return self.sell(trading_pair, amount, order_type, price, **kwargs)

    def batch_order_create(self, orders_to_create: List[Union[LimitOrder, MarketOrder]]
                           ) -> List[Union[LimitOrder, MarketOrder]]:
        """places the orders one by one; returns them with their new ids"""
        results = []
        for order in orders_to_create:
            order_type = OrderType.LIMIT if isinstance(order, LimitOrder) else OrderType.MARKET
            size = order.quantity if order_type == OrderType.LIMIT else order.amount
            price = order.price if order_type == OrderType.LIMIT else s_decimal_NaN
            if order.is_buy:
                oid = self.buy(trading_pair=order.trading_pair, amount=size, order_type=order_type, price=price)
            else:
                oid = self.sell(trading_pair=order.trading_pair, amount=size, order_type=order_type, price=price)
            if order_type == OrderType.LIMIT:
                results.append(LimitOrder(client_order_id=oid, trading_pair=order.trading_pair, is_buy=order.is_buy,
                                          base_currency=order.base_currency, quote_currency=order.quote_currency,
                                          price=order.price, quantity=size, filled_quantity=order.filled_quantity,
                                          creation_timestamp=order.creation_timestamp, status=order.status))
            else:
                results.append(MarketOrder(order_id=oid, trading_pair=order.trading_pair, is_buy=order.is_buy,
                                           base_asset=order.base_asset, quote_asset=order.quote_asset, amount=size,
                                           timestamp=order.timestamp))
        return results

    def c_cancel(self, trading_pair: str, client_order_id: str):
        self.cancel(trading_pair, client_order_id)

    def cancel(self, trading_pair: str, client_order_id: str):
        raise NotImplementedError

    def batch_order_cancel(self, orders_to_cancel: List[LimitOrder]):
        for order in orders_to_cancel:
            self.cancel(trading_pair=order.trading_pair, client_order_id=order.client_order_id)

    def c_stop_tracking_order(self, order_id: str):
        raise NotImplementedError

    def stop_tracking_order(self, order_id: str):
        raise NotImplementedError

    def get_all_balances(self) -> Dict[str, Decimal]:
        return self._account_balances.copy()

    def c_get_balance(self, currency: str):
        return self.get_balance(currency)

    def get_balance(self, currency: str) -> Decimal:
        return self._account_balances.get(currency, s_decimal_0)

    def apply_balance_limit(self, currency: str, available_balance: Decimal, limit: Decimal) -> Decimal:
        """a balance limit minus what open orders lock plus what fills brought, at least 0, at most the balance"""
        limit -= self.in_flight_asset_balances(self.in_flight_orders).get(currency, s_decimal_0)
        limit += self.order_filled_balances().get(currency, s_decimal_0)
        limit = max(limit, s_decimal_0)
        return min(available_balance, limit)

    def apply_balance_update_since_snapshot(self, currency: str, available_balance: Decimal) -> Decimal:
        snapshot_bal = self.in_flight_asset_balances(self._in_flight_orders_snapshot).get(currency, s_decimal_0)
        in_flight_bal = self.in_flight_asset_balances(self.in_flight_orders).get(currency, s_decimal_0)
        filled_bal = self.order_filled_balances(self._in_flight_orders_snapshot_timestamp).get(currency, s_decimal_0)
        return available_balance + snapshot_bal - in_flight_bal + filled_bal

    def c_get_available_balance(self, currency: str):
        return self.get_available_balance(currency)

    def get_available_balance(self, currency: str) -> Decimal:
        available = self._account_available_balances.get(currency, s_decimal_0)
        if not self._real_time_balance_update:
            available = self.apply_balance_update_since_snapshot(currency, available)
        limits = self.get_exchange_limit_config(self.name)
        if currency in limits:
            available = self.apply_balance_limit(currency, available, Decimal(str(limits[currency])))
        return available

    def c_get_price(self, trading_pair: str, is_buy: bool):
        return self.get_price(trading_pair, is_buy)

    def get_price(self, trading_pair: str, is_buy: bool, amount: Decimal = s_decimal_NaN) -> Decimal:
        raise NotImplementedError

    def c_get_order_price_quantum(self, trading_pair: str, price):
        return self.get_order_price_quantum(trading_pair, price)

    def get_order_price_quantum(self, trading_pair: str, price: Decimal) -> Decimal:
        raise NotImplementedError

    def c_get_order_size_quantum(self, trading_pair: str, order_size):
        return self.get_order_size_quantum(trading_pair, order_size)

    def get_order_size_quantum(self, trading_pair: str, order_size: Decimal) -> Decimal:
        raise NotImplementedError

    def c_quantize_order_price(self, trading_pair: str, price):
        """price rounded down to the price quantum (NaN stays NaN)"""
        if price.is_nan():
            return price
        quantum = self.c_get_order_price_quantum(trading_pair, price)
        return (price // quantum) * quantum

    def quantize_order_price(self, trading_pair: str, price: Decimal) -> Decimal:
        return self.c_quantize_order_price(trading_pair, price)

    def c_quantize_order_amount(self, trading_pair: str, amount, price=s_decimal_NaN):
        """amount rounded down to the size quantum"""
        quantum = self.c_get_order_size_quantum(trading_pair, amount)
        return (amount // quantum) * quantum

    def quantize_order_amount(self, trading_pair: str, amount: Decimal) -> Decimal:
        return self.c_quantize_order_amount(trading_pair, amount)

    async def get_quote_price(self, trading_pair: str, is_buy: bool, amount: Decimal) -> Decimal:
        raise NotImplementedError

    async def get_order_price(self, trading_pair: str, is_buy: bool, amount: Decimal) -> Decimal:
        raise NotImplementedError

    @property
    def available_balances(self) -> Dict[str, Decimal]:
        return self._account_available_balances

    def add_trade_fills_from_market_recorder(self, current_trade_fills: Set[TradeFillOrderDetails]):
        self._current_trade_fills.update(current_trade_fills)

    def add_exchange_order_ids_from_market_recorder(self, current_exchange_order_ids: Dict[str, str]):
        self._exchange_order_ids.update(current_exchange_order_ids)

    def is_confirmed_new_order_filled_event(self, exchange_trade_id: str, exchange_order_id: str, trading_pair: str):
        known = TradeFillOrderDetails(self.display_name, exchange_trade_id, trading_pair) in self._current_trade_fills
        return (not known) and (exchange_order_id in set(self._exchange_order_ids.keys()))

    def trade_fee_schema(self):
        if self._trade_fee_schema is None:
            self._trade_fee_schema = TradeFeeSchemaLoader.configured_schema_for_exchange(exchange_name=self.name)
        return self._trade_fee_schema

    async def all_trading_pairs(self) -> List[str]:
        raise NotImplementedError

    async def _update_balances(self):
        raise NotImplementedError

    def _time(self) -> float:
        return time.time()

    async def _sleep(self, delay: float):
        await asyncio.sleep(delay)
