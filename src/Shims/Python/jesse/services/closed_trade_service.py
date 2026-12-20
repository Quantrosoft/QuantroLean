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
"""jesse.services.closed_trade_service: builds the current trade from executed orders and closes it."""
import numpy as np

import jesse.helpers as jh
from jesse.models.ClosedTrade import ClosedTrade
from jesse.services import logger
from jesse.store import store


def create_trade_from_dict(attributes: dict) -> ClosedTrade:
    if attributes.get('created_at') is None:
        attributes['created_at'] = jh.now_to_timestamp()
    return ClosedTrade(attributes)


def add_executed_order(order) -> None:
    t = store.closed_trades._get_current_trade(order.exchange, order.symbol)
    if not order.is_partially_filled:
        order.trade_id = t.id
        t.orders.append(order)
    add_order_record_only(order)


def add_order_record_only(order) -> None:
    t = store.closed_trades._get_current_trade(order.exchange, order.symbol)
    prev = getattr(order, '_recorded_fill_qty', 0.0)
    now = abs(order.filled_qty or 0.0)
    inc = now - prev
    if inc <= 0:
        return
    order._recorded_fill_qty = now
    price = order.price
    avg = (order.vars or {}).get('filled_avg_price')
    if avg is not None:
        value = now * avg
        price = (value - getattr(order, '_recorded_fill_value', 0.0)) / inc
        order._recorded_fill_value = value
    if order.side == 'buy':
        t.buy_orders.append(np.array([inc, price]))
    elif order.side == 'sell':
        t.sell_orders.append(np.array([inc, price]))
    else:
        raise Exception(f"Invalid order side: {order.side}")


def open_trade(position, p_orders: list = None) -> None:
    t = store.closed_trades._get_current_trade(position.exchange_name, position.symbol)
    t.opened_at = position.opened_at
    t.leverage = position.leverage
    t.timeframe = position.strategy.timeframe
    t.strategy_name = position.strategy.name
    t.exchange = position.exchange_name
    t.symbol = position.symbol
    t.type = position.type
    t.session_id = store.app.session_id
    for o in p_orders or []:
        o.trade_id = t.id
        add_order_record_only(o)


def close_trade(position) -> None:
    t = store.closed_trades._get_current_trade(position.exchange_name, position.symbol)
    if not t.is_open:
        logger.info("Unable to close a trade that is not yet open. If you're getting this in the live mode, it is "
                    "likely due to an unstable connection to the exchange, either on your side or the exchange's side. "
                    "Please submit a report using the report button so that Jesse's support team can investigate the "
                    "issue.")
        return
    t.closed_at = position.closed_at
    position.strategy.trades_count += 1
    store.closed_trades.trades.append(t)
    store.closed_trades.record_closure(t)
    cur = position.exchange.settlement_currency.upper()
    pnl = t.pnl
    outcome = 'win' if pnl > 0 else 'loss' if pnl < 0 else 'flat'
    logger.info(f'{outcome} Trade closed | {t.symbol} | {t.type.upper()} | {store.app.exchange_label(t.exchange)}\n'
                f'Qty: {t.qty} | Entry: {jh.format_price(t.entry_price)} | Exit: {jh.format_price(t.exit_price)}\n'
                f'Net PnL: {pnl:+.2f} {cur} ({t.pnl_percentage:+.2f}%) | Fees: {jh.format_price(t.fee)} {cur}')
    store.closed_trades._reset_current_trade(position.exchange_name, position.symbol)
