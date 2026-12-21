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
"""PaperTradeExchange: a simulated exchange on top of composite order books.

Behaviour (measured against hummingbot dev-2.12.0 and its documented engine):
- buy / sell draw a random order id ("buy://PAIR/" + 13 random bytes in hex), quantize price and amount, and
  announce the created order 0.01 s later (an asyncio task).
- A market order waits in a queue and fills TRADE_EXECUTION_DELAY (5 s) after it was placed, walking the book;
  one OrderFilled per book level, then BuyOrderCompleted / SellOrderCompleted.
- A limit order rests in a per-pair list sorted by (price, order id). On each tick the bids whose price is at or
  above the best ask fill (highest first), then the asks at or below the best bid (lowest first), each in full at
  its own price, as maker. A trade event of the book fills the orders it crosses the same way.
- Not enough balance for a fill: a market order fails (MarketOrderFailure), a limit order is cancelled.
- A pair whose last resting order fills is dropped from the map and, as in the original, the pair after it is
  not checked in that tick."""
import asyncio
import math
import random
from collections import defaultdict, deque
from decimal import ROUND_DOWN, Decimal
from typing import Callable, Dict, List, Optional, Tuple

from hummingbot.connector.budget_checker import BudgetChecker
from hummingbot.connector.connector_metrics_collector import DummyMetricsCollector
from hummingbot.connector.exchange.paper_trade.trading_pair import TradingPair
from hummingbot.connector.exchange_base import ExchangeBase
from hummingbot.core.data_type.cancellation_result import CancellationResult
from hummingbot.core.data_type.common import OrderType, PositionAction, TradeType
from hummingbot.core.data_type.composite_order_book import CompositeOrderBook
from hummingbot.core.data_type.limit_order import LimitOrder
from hummingbot.core.data_type.order_book import OrderBook
from hummingbot.core.data_type.order_candidate import OrderCandidate
from hummingbot.core.event.event_listener import EventListener
from hummingbot.core.event.events import (
    BuyOrderCompletedEvent,
    BuyOrderCreatedEvent,
    LimitOrderStatus,
    MarketEvent,
    MarketOrderFailureEvent,
    OrderBookEvent,
    OrderBookTradeEvent,
    OrderCancelledEvent,
    OrderFilledEvent,
    SellOrderCompletedEvent,
    SellOrderCreatedEvent,
)
from hummingbot.core.network_iterator import NetworkStatus
from hummingbot.core.utils.async_utils import safe_ensure_future
from hummingbot.core.utils.estimate_fee import build_trade_fee

ptm_logger = None
s_decimal_0 = Decimal(0)


class QuantizationParams:
    def __init__(self, trading_pair: str, price_precision: int, price_decimals: int, order_size_precision: int,
                 order_size_decimals: int):
        self.trading_pair = trading_pair
        self.price_precision = int(price_precision)
        self.price_decimals = int(price_decimals)
        self.order_size_precision = int(order_size_precision)
        self.order_size_decimals = int(order_size_decimals)

    def __repr__(self) -> str:
        return (f"QuantizationParams('{self.trading_pair}', {self.price_precision}, {self.price_decimals}, "
                f"{self.order_size_precision}, {self.order_size_decimals})")


class QueuedOrder:
    def __init__(self, create_timestamp: float, order_id: str, is_buy: bool, trading_pair: str, amount: Decimal):
        self.create_timestamp = float(create_timestamp)
        self._order_id = order_id
        self._is_buy = bool(is_buy)
        self._trading_pair = trading_pair
        self._amount = amount

    @property
    def timestamp(self) -> float:
        return self.create_timestamp

    @property
    def order_id(self) -> str:
        return self._order_id

    @property
    def is_buy(self) -> bool:
        return self._is_buy

    @property
    def trading_pair(self) -> str:
        return self._trading_pair

    @property
    def amount(self) -> Decimal:
        return self._amount

    def __repr__(self) -> str:
        return (f"QueuedOrder({self.create_timestamp}, '{self.order_id}', {self.is_buy}, '{self.trading_pair}', "
                f"{self.amount})")


class OrderBookTradeListener(EventListener):
    def __init__(self, market):
        super().__init__()
        self._market = market

    def c_call(self, event_object):
        try:
            self._market.match_trade_to_limit_orders(event_object)
        except Exception:
            import logging
            logging.getLogger(__name__).error("Error call trade listener.", exc_info=True)


class OrderBookMarketOrderFillListener(EventListener):
    def __init__(self, market):
        super().__init__()
        self._market = market

    def c_call(self, event_object):
        if event_object.trading_pair not in self._market.order_books or event_object.order_type != OrderType.MARKET:
            return
        self._market.order_books[event_object.trading_pair].record_filled_order(event_object)


def _order_key(order: LimitOrder):
    return (order.price, order.client_order_id)


def _insert_sorted(orders: List[LimitOrder], order: LimitOrder):
    """a set ordered by (price, id): an equal key is not inserted twice"""
    key = _order_key(order)
    lo, hi = 0, len(orders)
    while lo < hi:
        mid = (lo + hi) // 2
        mid_key = _order_key(orders[mid])
        if mid_key < key:
            lo = mid + 1
        else:
            hi = mid
    if lo < len(orders) and _order_key(orders[lo]) == key:
        return
    orders.insert(lo, order)


class PaperTradeExchange(ExchangeBase):
    TRADE_EXECUTION_DELAY = 5.0
    ORDER_FILLED_EVENT_TAG = MarketEvent.OrderFilled.value
    SELL_ORDER_COMPLETED_EVENT_TAG = MarketEvent.SellOrderCompleted.value
    BUY_ORDER_COMPLETED_EVENT_TAG = MarketEvent.BuyOrderCompleted.value
    MARKET_ORDER_CANCELED_EVENT_TAG = MarketEvent.OrderCancelled.value
    MARKET_ORDER_FAILURE_EVENT_TAG = MarketEvent.OrderFailure.value
    ORDER_BOOK_TRADE_EVENT_TAG = OrderBookEvent.TradeEvent.value
    MARKET_SELL_ORDER_CREATED_EVENT_TAG = MarketEvent.SellOrderCreated.value
    MARKET_BUY_ORDER_CREATED_EVENT_TAG = MarketEvent.BuyOrderCreated.value

    # set before __init__ runs: the base class names its event logger with display_name
    _exchange_name = None

    def __init__(self, order_book_tracker, target_market: Callable, exchange_name: str,
                 balance_asset_limit: Optional[Dict[str, Dict[str, Decimal]]] = None,
                 rate_limits_share_pct: Decimal = Decimal("100")):
        self._bid_limit_orders: Dict[str, List[LimitOrder]] = {}
        self._ask_limit_orders: Dict[str, List[LimitOrder]] = {}
        self._erased_pairs = set()
        order_book_tracker.data_source.order_book_create_function = lambda: CompositeOrderBook()
        super().__init__(balance_asset_limit, rate_limits_share_pct)
        self._set_order_book_tracker(order_book_tracker)
        self._budget_checker = BudgetChecker(exchange=self)
        self._exchange_name = exchange_name
        self._account_balances = {}
        self._account_available_balances = {}
        self._paper_trade_market_initialized = False
        self._trading_pairs = {}
        self._queued_orders = deque()
        self._quantization_params = {}
        self._order_book_trade_listener = OrderBookTradeListener(self)
        self._target_market = target_market
        self._market_order_filled_listener = OrderBookMarketOrderFillListener(self)
        self.c_add_listener(self.ORDER_FILLED_EVENT_TAG, self._market_order_filled_listener)
        self._trade_volume_metric_collector = DummyMetricsCollector()

    @property
    def budget_checker(self) -> BudgetChecker:
        return self._budget_checker

    @classmethod
    def random_order_id(cls, order_side: str, trading_pair: str) -> str:
        vals = [random.choice(range(0, 256)) for _ in range(0, 13)]
        return f"{order_side}://" + trading_pair + "/" + "".join(f"{v:02x}" for v in vals)

    def init_paper_trade_market(self):
        for pair, book in self.order_book_tracker.order_books.items():
            assert type(book) is CompositeOrderBook
            base, quote = self.split_trading_pair(pair)
            self._trading_pairs[self._target_market.convert_from_exchange_trading_pair(pair)] = \
                TradingPair(pair, base, quote)
            book.c_add_listener(self.ORDER_BOOK_TRADE_EVENT_TAG, self._order_book_trade_listener)

    def split_trading_pair(self, trading_pair: str) -> Tuple[str, str]:
        return self._target_market.split_trading_pair(trading_pair)

    @property
    def trading_pair(self) -> Dict[str, TradingPair]:
        return self._trading_pairs

    @property
    def trading_pairs(self) -> List[str]:
        return [p for p in self._trading_pairs]

    @property
    def name(self) -> str:
        return self._exchange_name

    @property
    def display_name(self) -> str:
        return f"{self._exchange_name}_PaperTrade"

    @property
    def order_books(self) -> Dict[str, CompositeOrderBook]:
        return self.order_book_tracker.order_books

    @property
    def status_dict(self) -> Dict[str, bool]:
        return {"order_books_initialized": self.order_book_tracker and len(self.order_book_tracker.order_books) > 0}

    @property
    def ready(self):
        if not self.order_book_tracker.ready:
            return False
        if all(self.status_dict.values()):
            if not self._paper_trade_market_initialized:
                self.init_paper_trade_market()
                self._paper_trade_market_initialized = True
            return True
        return False

    @property
    def queued_orders(self):
        return self._queued_orders

    @property
    def limit_orders(self) -> List[LimitOrder]:
        """bids per pair from the highest price down, then asks per pair from the lowest price up"""
        result = []
        for orders in self._bid_limit_orders.values():
            result.extend(reversed(orders))
        for orders in self._ask_limit_orders.values():
            result.extend(orders)
        return result

    @property
    def on_hold_balances(self) -> Dict[str, Decimal]:
        held = defaultdict(Decimal)
        for order in self.limit_orders:
            if order.is_buy:
                held[order.quote_currency] += order.quantity * order.price
            else:
                held[order.base_currency] += order.quantity
        return held

    @property
    def available_balances(self) -> Dict[str, Decimal]:
        available = self._account_balances.copy()
        held = self.on_hold_balances
        for currency in available:
            available[currency] -= held[currency]
        return available

    # network
    def c_start(self, clock, timestamp: float):
        ExchangeBase.c_start(self, clock, timestamp)

    async def start_network(self):
        await self.stop_network()
        self.order_book_tracker.start()

    async def stop_network(self):
        self.order_book_tracker.stop()

    async def check_network(self) -> NetworkStatus:
        return NetworkStatus.CONNECTED

    # balances
    def c_set_balance(self, currency: str, balance):
        self._account_balances[currency.upper()] = Decimal(balance)

    def c_get_balance(self, currency: str):
        if currency.upper() not in self._account_balances:
            self.logger().warning(f"Account balance does not have asset {currency.upper()}.")
            return Decimal(0.0)
        return self._account_balances[currency.upper()]

    def c_tick(self, timestamp: float):
        ExchangeBase.c_tick(self, timestamp)
        self.c_process_market_orders()
        self.c_process_crossed_limit_orders()

    # order placement
    def _place(self, is_buy: bool, trading_pair: str, amount, order_type, price) -> str:
        if trading_pair not in self._trading_pairs:
            raise ValueError(f"Trading pair '{trading_pair}' does not existing in current data set.")
        order_id = self.random_order_id("buy" if is_buy else "sell", trading_pair)
        pair = self._trading_pairs[trading_pair]
        q_price = self.c_quantize_order_price(trading_pair, price) if order_type is OrderType.LIMIT else s_decimal_0
        q_amount = self.c_quantize_order_amount(trading_pair, amount)
        if order_type is OrderType.MARKET:
            self._queued_orders.append(QueuedOrder(self._current_timestamp, order_id, is_buy, trading_pair, q_amount))
        elif order_type is OrderType.LIMIT:
            book = self._bid_limit_orders if is_buy else self._ask_limit_orders
            orders = book.get(trading_pair)
            if orders is None:
                orders = book[trading_pair] = []
            _insert_sorted(orders, LimitOrder(order_id, trading_pair, is_buy, pair.base_asset, pair.quote_asset,
                                              q_price, q_amount, None, int(self._current_timestamp * 1e6),
                                              LimitOrderStatus(0), PositionAction("NIL")))
        if is_buy:
            event = BuyOrderCreatedEvent(self._current_timestamp, order_type, trading_pair, q_amount, q_price,
                                         order_id, self._current_timestamp)
            tag = self.MARKET_BUY_ORDER_CREATED_EVENT_TAG
        else:
            event = SellOrderCreatedEvent(self._current_timestamp, order_type, trading_pair, q_amount, q_price,
                                          order_id, self._current_timestamp)
            tag = self.MARKET_SELL_ORDER_CREATED_EVENT_TAG
        safe_ensure_future(self.trigger_event_async(tag, event))
        return order_id

    def c_buy(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_0, kwargs={}):
        return self._place(True, trading_pair, amount, order_type, price)

    def c_sell(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_0, kwargs={}):
        return self._place(False, trading_pair, amount, order_type, price)

    # market orders
    def _execute_market(self, is_buy: bool, order_id: str, trading_pair: str, amount):
        quote = self._trading_pairs[trading_pair].quote_asset
        base = self._trading_pairs[trading_pair].base_asset
        quote_balance = self.c_get_balance(quote)
        base_balance = self.c_get_balance(base)
        book = self.order_books[trading_pair]
        entries = book.simulate_buy(float(amount)) if is_buy else book.simulate_sell(float(amount))
        avg_price = Decimal(0)
        for entry in entries:
            avg_price += Decimal(entry.price) * Decimal(entry.amount)
        avg_price = avg_price / amount
        candidate = OrderCandidate(trading_pair=trading_pair, is_maker=False, order_type=OrderType.MARKET,
                                   order_side=TradeType.BUY if is_buy else TradeType.SELL, amount=amount,
                                   price=avg_price, from_total_balances=True)
        adjusted = self._budget_checker.populate_collateral_entries(candidate)
        spent = adjusted.order_collateral.amount
        acquired = adjusted.potential_returns.amount
        if is_buy and spent > quote_balance:
            self.logger().warning(f"Insufficient {quote} balance available for buy order. "
                                  f"{quote_balance} {quote} available vs. "
                                  f"{spent} {quote} required for the order.")
            self.c_trigger_event(self.MARKET_ORDER_FAILURE_EVENT_TAG,
                                 MarketOrderFailureEvent(self._current_timestamp, order_id, OrderType.MARKET))
            return
        if not is_buy and spent > base_balance:
            self.logger().warning(f"Insufficient {base} balance available for sell order. "
                                  f"{base_balance} {base} available vs. "
                                  f"{amount} {base} required for the order.")
            self.c_trigger_event(self.MARKET_ORDER_FAILURE_EVENT_TAG,
                                 MarketOrderFailureEvent(self._current_timestamp, order_id, OrderType.MARKET))
            return
        if is_buy:
            self.c_set_balance(quote, quote_balance - spent)
            self.c_set_balance(base, base_balance + acquired)
        else:
            self.c_set_balance(quote, quote_balance + acquired)
            self.c_set_balance(base, base_balance - spent)
        # the fee of a market fill is built as a taker buy of zero size, for both sides
        fees = build_trade_fee(exchange=self.name, is_maker=False, base_currency="", quote_currency="",
                               order_type=OrderType.LIMIT, order_side=TradeType.BUY, amount=Decimal("0"),
                               price=Decimal("0"))
        side = TradeType.BUY if is_buy else TradeType.SELL
        for fill in OrderFilledEvent.order_filled_events_from_order_book_rows(
                self._current_timestamp, order_id, trading_pair, side, OrderType.MARKET, fees, entries):
            self.c_trigger_event(self.ORDER_FILLED_EVENT_TAG, fill)
        if is_buy:
            self.c_trigger_event(self.BUY_ORDER_COMPLETED_EVENT_TAG, BuyOrderCompletedEvent(
                self._current_timestamp, order_id, base, quote, acquired, spent, OrderType.MARKET))
        else:
            self.c_trigger_event(self.SELL_ORDER_COMPLETED_EVENT_TAG, SellOrderCompletedEvent(
                self._current_timestamp, order_id, base, quote, spent, acquired, OrderType.MARKET))

    def c_execute_buy(self, order_id: str, trading_pair: str, amount):
        self._execute_market(True, order_id, trading_pair, amount)

    def c_execute_sell(self, order_id: str, trading_pair: str, amount):
        self._execute_market(False, order_id, trading_pair, amount)

    def c_process_market_orders(self):
        while len(self._queued_orders) > 0:
            front = self._queued_orders[0]
            if front.create_timestamp <= self._current_timestamp - self.TRADE_EXECUTION_DELAY:
                self._queued_orders.popleft()
                try:
                    if front.is_buy:
                        self.c_execute_buy(front.order_id, front.trading_pair, front.amount)
                    else:
                        self.c_execute_sell(front.order_id, front.trading_pair, front.amount)
                except Exception:
                    self.logger().error("Error executing queued order.", exc_info=True)
            else:
                return

    # limit orders
    def c_delete_limit_order(self, book: Dict[str, List[LimitOrder]], trading_pair: str, order: LimitOrder):
        try:
            orders = book[trading_pair]
            orders.remove(order)
            if not orders:
                del book[trading_pair]
                self._erased_pairs.add((id(book), trading_pair))
            return True
        except Exception:
            self.logger().error("Error deleting limit order.", exc_info=True)
            return False

    def _fill_limit_order(self, is_buy: bool, book: Dict[str, List[LimitOrder]], order: LimitOrder):
        pair = order.trading_pair
        quote = order.quote_currency
        base = order.base_currency
        order_id = order.client_order_id
        amount = order.quantity
        price = order.price
        quote_balance = self.c_get_balance(quote)
        base_balance = self.c_get_balance(base)
        candidate = OrderCandidate(trading_pair=pair, is_maker=True, order_type=OrderType.LIMIT,
                                   order_side=TradeType.BUY if is_buy else TradeType.SELL, amount=amount,
                                   price=price, from_total_balances=True)
        adjusted = self._budget_checker.populate_collateral_entries(candidate)
        spent = adjusted.order_collateral.amount
        acquired = adjusted.potential_returns.amount
        if is_buy and spent > quote_balance:
            self.logger().warning(f"Not enough {quote} balance to fill limit buy order on {pair}. "
                                  f"{spent:.8g} {quote} needed vs. "
                                  f"{quote_balance:.8g} {quote} available.")
            self.c_delete_limit_order(book, pair, order)
            self.c_trigger_event(self.MARKET_ORDER_CANCELED_EVENT_TAG,
                                 OrderCancelledEvent(self._current_timestamp, order_id))
            return
        if not is_buy and spent > base_balance:
            self.logger().warning(f"Not enough {base} balance to fill limit sell order on {pair}. "
                                  f"{spent:.8g} {base} needed vs. "
                                  f"{base_balance:.8g} {base} available.")
            self.c_delete_limit_order(book, pair, order)
            self.c_trigger_event(self.MARKET_ORDER_CANCELED_EVENT_TAG,
                                 OrderCancelledEvent(self._current_timestamp, order_id))
            return
        if is_buy:
            self.c_set_balance(quote, quote_balance - spent)
            self.c_set_balance(base, base_balance + acquired)
        else:
            self.c_set_balance(quote, quote_balance + acquired)
            self.c_set_balance(base, base_balance - spent)
        side = TradeType.BUY if is_buy else TradeType.SELL
        fees = build_trade_fee(exchange=self.name, is_maker=True, base_currency="", quote_currency="",
                               order_type=OrderType.LIMIT, order_side=side, amount=Decimal("0"), price=Decimal("0"))
        self.c_trigger_event(self.ORDER_FILLED_EVENT_TAG, OrderFilledEvent(
            self._current_timestamp, order_id, pair, side, OrderType.LIMIT, order.price, order.quantity, fees,
            exchange_trade_id=str(int(self._time() * 1e6))))
        if is_buy:
            self.c_trigger_event(self.BUY_ORDER_COMPLETED_EVENT_TAG, BuyOrderCompletedEvent(
                self._current_timestamp, order_id, base, quote, acquired, spent, OrderType.LIMIT))
        else:
            self.c_trigger_event(self.SELL_ORDER_COMPLETED_EVENT_TAG, SellOrderCompletedEvent(
                self._current_timestamp, order_id, base, quote, spent, acquired, OrderType.LIMIT))
        self.c_delete_limit_order(book, pair, order)

    def c_process_limit_order(self, is_buy: bool, book: Dict[str, List[LimitOrder]], order: LimitOrder):
        orders = book.get(order.trading_pair)
        if orders is None or order not in orders:
            return
        try:
            self._fill_limit_order(is_buy, book, order)
        except Exception:
            self.logger().error("Error processing limit order.", exc_info=True)

    def c_process_crossed_limit_orders_for_trading_pair(self, is_buy: bool, book: Dict[str, List[LimitOrder]],
                                                        trading_pair: str):
        """resting orders the opposite side of the book has crossed fill now"""
        opposite = self.c_get_price(trading_pair, is_buy)
        orders = book[trading_pair]
        crossed = []
        if is_buy:
            for order in reversed(orders):
                if opposite > order.price:
                    break
                crossed.append(order)
        else:
            for order in orders:
                if opposite < order.price:
                    break
                crossed.append(order)
        for order in crossed:
            self.c_process_limit_order(is_buy, book, order)

    def c_process_crossed_limit_orders(self):
        for is_buy, book in ((True, self._bid_limit_orders), (False, self._ask_limit_orders)):
            pairs = list(book.keys())
            i = 0
            while i < len(pairs):
                pair = pairs[i]
                if pair in book:
                    self._erased_pairs.discard((id(book), pair))
                    self.c_process_crossed_limit_orders_for_trading_pair(is_buy, book, pair)
                    if (id(book), pair) in self._erased_pairs:
                        i += 1   # the original's map iterator steps past the next pair as well
                i += 1
            self._erased_pairs.clear()

    def c_match_trade_to_limit_orders(self, trade_event):
        """a book trade fills the resting orders it crossed: a sell trade the bids above its price, a buy trade the
        asks below it"""
        is_maker_buy = trade_event.type is TradeType.SELL
        trade_price = trade_event.price
        book = self._bid_limit_orders if is_maker_buy else self._ask_limit_orders
        orders = book.get(trade_event.trading_pair)
        if orders is None:
            return
        crossed = []
        if is_maker_buy:
            for order in reversed(orders):
                if order.price <= trade_price:
                    break
                crossed.append(order)
        else:
            for order in orders:
                if order.price >= trade_price:
                    break
                crossed.append(order)
        for order in crossed:
            self.c_process_limit_order(is_maker_buy, book, order)

    def c_get_available_balance(self, currency: str):
        return self.available_balances.get(currency.upper(), s_decimal_0)

    async def cancel_all(self, timeout_seconds: float) -> List[CancellationResult]:
        results = []
        for book in (self._bid_limit_orders, self._ask_limit_orders):
            for pair in self._trading_pairs.keys():
                results.extend(self.c_cancel_order_from_orders_map(book, pair, cancel_all=True))
        return results

    def c_cancel_order_from_orders_map(self, book: Dict[str, List[LimitOrder]], trading_pair: str,
                                       cancel_all: bool = False, client_order_id: str = None):
        try:
            orders = book.get(trading_pair)
            if orders is None:
                return []
            chosen = [o for o in orders if cancel_all or o.client_order_id == client_order_id]
            results = []
            for order in chosen:
                ok = self.c_delete_limit_order(book, trading_pair, order)
                results.append(CancellationResult(order.client_order_id, ok))
                self.c_trigger_event(self.MARKET_ORDER_CANCELED_EVENT_TAG,
                                     OrderCancelledEvent(self._current_timestamp, order.client_order_id))
            return results
        except Exception:
            self.logger().error("Error canceling order.", exc_info=True)
            return None

    def c_cancel(self, trading_pair: str, client_order_id: str):
        is_maker_buy = client_order_id.split("://")[0].upper() == "BUY"
        book = self._bid_limit_orders if is_maker_buy else self._ask_limit_orders
        self.c_cancel_order_from_orders_map(book, trading_pair, False, client_order_id)

    def c_get_fee(self, base_asset, quote_asset, order_type, order_side, amount, price, is_maker=None):
        return build_trade_fee(self.name,
                               is_maker=is_maker if is_maker is not None
                               else order_type in [OrderType.LIMIT, OrderType.LIMIT_MAKER],
                               base_currency=base_asset, quote_currency=quote_asset, order_type=order_type,
                               order_side=order_side, amount=amount, price=price)

    def c_get_order_book(self, trading_pair: str) -> OrderBook:
        if trading_pair not in self._trading_pairs:
            raise ValueError(f"No order book exists for '{trading_pair}'.")
        trading_pair = self._target_market.convert_to_exchange_trading_pair(trading_pair)
        return self._order_book_tracker.order_books[trading_pair]

    def c_get_order_price_quantum(self, trading_pair: str, price):
        if trading_pair in self._quantization_params:
            q = self._quantization_params[trading_pair]
            decimals_quantum = Decimal(f"1e-{q.price_decimals}")
            if price.is_finite() and price > s_decimal_0:
                precision_quantum = Decimal(f"1e{math.ceil(math.log10(price)) - q.price_precision}")
            else:
                precision_quantum = Decimal(0)
            return max(precision_quantum, decimals_quantum)
        return Decimal("1e-10")

    def get_order_price_quantum(self, trading_pair: str, price: Decimal) -> Decimal:
        return self.c_get_order_price_quantum(trading_pair, price)

    def c_get_order_size_quantum(self, trading_pair: str, order_size):
        if trading_pair in self._quantization_params:
            q = self._quantization_params[trading_pair]
            decimals_quantum = Decimal(f"1e-{q.order_size_decimals}")
            if order_size.is_finite() and order_size > s_decimal_0:
                precision_quantum = Decimal(f"1e{math.ceil(math.log10(order_size)) - q.order_size_precision}")
            else:
                precision_quantum = Decimal(0)
            return max(precision_quantum, decimals_quantum)
        return Decimal("1e-7")

    def c_quantize_order_price(self, trading_pair: str, price):
        price = Decimal("%.7g" % price)
        quantum = self.c_get_order_price_quantum(trading_pair, price)
        return (price // quantum) * quantum

    def c_quantize_order_amount(self, trading_pair: str, amount, price=s_decimal_0):
        amount = amount.quantize(Decimal("1e-7"), rounding=ROUND_DOWN)
        if amount <= 1e-7:
            amount = Decimal("0")
        quantum = self.c_get_order_size_quantum(trading_pair, amount)
        return (amount // quantum) * quantum

    def get_available_balance(self, currency: str) -> Decimal:
        return self.c_get_available_balance(currency)

    def get_all_balances(self) -> Dict[str, Decimal]:
        return self._account_balances.copy()

    def match_trade_to_limit_orders(self, event_object: OrderBookTradeEvent):
        self.c_match_trade_to_limit_orders(event_object)

    def set_balance(self, currency: str, balance: Decimal):
        self.c_set_balance(currency, balance)

    def get_price(self, trading_pair: str, is_buy: bool) -> Decimal:
        return self.c_get_price(trading_pair, is_buy)

    def buy(self, trading_pair: str, amount: Decimal, order_type=OrderType.MARKET, price: Decimal = s_decimal_0,
            **kwargs) -> str:
        return self.c_buy(trading_pair, amount, order_type, price, kwargs)

    def sell(self, trading_pair: str, amount: Decimal, order_type=OrderType.MARKET, price: Decimal = s_decimal_0,
             **kwargs) -> str:
        return self.c_sell(trading_pair, amount, order_type, price, kwargs)

    def cancel(self, trading_pair: str, client_order_id: str):
        return self.c_cancel(trading_pair, client_order_id)

    def get_fee(self, base_currency: str, quote_currency: str, order_type: OrderType, order_side: TradeType,
                amount: Decimal, price: Decimal = s_decimal_0, is_maker: Optional[bool] = None):
        return self.c_get_fee(base_currency, quote_currency, order_type, order_side, amount, price, is_maker)

    def get_order_book(self, trading_pair: str) -> OrderBook:
        return self.c_get_order_book(trading_pair)

    def get_maker_order_type(self):
        return OrderType.LIMIT

    def get_taker_order_type(self):
        return OrderType.LIMIT

    async def trigger_event_async(self, event_tag, event):
        await asyncio.sleep(0.01)
        self.c_trigger_event(event_tag, event)
