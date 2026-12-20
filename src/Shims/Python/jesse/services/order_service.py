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
"""jesse.services.order_service: create, execute and cancel simulated orders.

A market order is queued in store.orders.to_execute and executed by execute_simulated_market_orders(); a reduce-only
order bigger than the position fills only the position's qty; the fee is the exchange fee rate on the filled
notional."""
from typing import List

import jesse.helpers as jh
import jesse.services.logger as logger
from jesse.config import config
from jesse.models.Order import Order
from jesse.services import closed_trade_service, position_service
from jesse.store import store


def _order_message(order: Order, event: str, qty: float = None) -> str:
    msg = (f'{event} | {order.symbol} | {store.app.exchange_label(order.exchange)} | {order.side.upper()} '
           f'{order.type.upper()} | Qty: {abs(order.qty if qty is None else qty)}')
    if order.price:
        msg += f' | Price: {jh.format_price(order.price)}'
    return msg


def create_order(attributes: dict, should_silent: bool = False, should_store: bool = True) -> Order:
    if attributes.get('created_at') is None:
        attributes['created_at'] = jh.now_to_timestamp()
    order = Order(attributes)
    if should_store:
        store.exchanges.get_exchange(order.exchange).on_order_submission(order)
        store.orders.add_order(order)
        if order.type == 'MARKET':
            store.orders.to_execute.append(order)
    return order


def execute_order(order: Order, silent: bool = False) -> None:
    if order.is_canceled or order.is_executed:
        return
    order.executed_at = jh.now_to_timestamp()
    order.status = 'EXECUTED'
    order.fee = order.fee or None
    if order.reduce_only:
        p = store.positions.get_position(order.exchange, order.symbol)
        pq = p.qty if p else 0.0
        order.filled_qty = -pq if (pq != 0 and abs(order.qty) > abs(pq)) else order.qty
    else:
        order.filled_qty = order.qty
    if order.fee is None:
        rate = jh.get_config(f'env.exchanges.{order.exchange}.fee')
        order.fee = rate * (abs(order.filled_qty or order.qty) * order.price)
    if not silent:
        logger.info(_order_message(order, 'Order executed', order.filled_qty))
    closed_trade_service.add_executed_order(order)
    store.exchanges.get_exchange(order.exchange).on_order_execution(order)
    p = store.positions.get_position(order.exchange, order.symbol)
    if p:
        position_service.on_executed_order(p, order)


def execute_order_partially(order: Order, silent: bool = False) -> None:
    order.executed_at = jh.now_to_timestamp()
    order.status = 'PARTIALLY FILLED'
    if order.fee is None:
        rate = jh.get_config(f'env.exchanges.{order.exchange}.fee')
        order.fee = rate * (abs(order.filled_qty or order.qty) * order.price)
    closed_trade_service.add_executed_order(order)
    p = store.positions.get_position(order.exchange, order.symbol)
    if p:
        position_service.on_executed_order(p, order)


def execute_simulated_market_orders() -> None:
    if not store.orders.to_execute:
        return
    for o in store.orders.to_execute:
        execute_order(o)
    store.orders.to_execute = []


def cancel_order(order: Order, silent: bool = False, source: str = '') -> None:
    if order.is_canceled or order.is_executed:
        return
    if source == 'stream' and order.is_queued:
        return
    order.canceled_at = jh.now_to_timestamp()
    order.status = 'CANCELED'
    if not silent:
        logger.info(_order_message(order, 'Order canceled'))
    store.exchanges.get_exchange(order.exchange).on_order_cancellation(order)


def initialize_orders_state() -> None:
    for ex in config['app']['trading_exchanges']:
        for sym in config['app']['trading_symbols']:
            store.orders.storage[f'{ex}-{sym}'] = []
            store.orders.active_storage[f'{ex}-{sym}'] = []


def get_entry_orders(exchange: str, symbol: str) -> List[Order]:
    p = store.positions.get_position(exchange, symbol)
    if p.is_close:
        return store.orders.get_orders(exchange, symbol).copy()
    side = jh.type_to_side(p.type)
    return [o for o in store.orders.get_active_orders(exchange, symbol) if o.side == side and not o.is_canceled]


def _exit_orders(orders, exchange, symbol) -> List[Order]:
    if len(orders) == 0:
        return []
    p = store.positions.get_position(exchange, symbol)
    if p.is_close:
        return []
    side = jh.type_to_side(p.type)
    return [o for o in orders if o.side != side and not o.is_canceled]


def get_exit_orders(exchange: str, symbol: str) -> List[Order]:
    return _exit_orders(store.orders.get_orders(exchange, symbol), exchange, symbol)


def get_active_exit_orders(exchange: str, symbol: str) -> List[Order]:
    return _exit_orders(store.orders.get_active_orders(exchange, symbol), exchange, symbol)


def update_active_orders(exchange: str, symbol: str):
    key = f'{exchange}-{symbol}'
    act = store.orders.active_storage
    cur = act.get(key)
    if not cur:
        if cur is None:
            act[key] = []
        return
    act[key] = [o for o in cur if not o.is_canceled and not o.is_executed]
