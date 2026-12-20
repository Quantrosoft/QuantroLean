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
"""jesse.services.position_service: positions per trading route and their update on each executed order (backtest)."""
import jesse.helpers as jh
from jesse.config import config
from jesse.exceptions import EmptyPosition, OpenPositionError
from jesse.models.Position import Position
from jesse.services import closed_trade_service, logger
from jesse.store import store
from jesse.utils import subtract_floats, sum_floats


def initialize_positions_state() -> None:
    for ex in config['app']['trading_exchanges']:
        for sym in config['app']['trading_symbols']:
            store.positions.storage[f'{ex}-{sym}'] = create_position(ex, sym)


def create_position(exchange_name: str, symbol: str, attributes: dict = None) -> Position:
    p = Position(attributes)
    if p.id is None:
        p.id = jh.generate_unique_id()
    p.exchange_name = exchange_name
    p.exchange = store.exchanges.get_exchange(exchange_name)
    p.symbol = symbol
    return p


def _update_qty(p: Position, qty: float, operation='set'):
    p.previous_qty = p.qty
    if p.exchange_type == 'spot':
        if operation == 'set':
            p.qty = qty * (1 - p.exchange.fee_rate)
        elif operation == 'add':
            p.qty = sum_floats(p.qty, qty * (1 - p.exchange.fee_rate))
        elif operation == 'subtract':
            p.qty = subtract_floats(p.qty, qty)
    elif p.exchange.uses_margin_accounting:
        if operation == 'set':
            p.qty = qty
        elif operation == 'add':
            p.qty = sum_floats(p.qty, qty)
        elif operation == 'subtract':
            p.qty = subtract_floats(p.qty, qty)
    else:
        raise NotImplementedError('exchange type not implemented')


def _mutating_close(p: Position, close_price: float) -> None:
    if p.is_close:
        raise EmptyPosition('The position is already closed.')
    p.exit_price = close_price
    p.closed_at = jh.now_to_timestamp()
    if p.exchange and p.exchange.uses_margin_accounting:
        q = abs(p.qty)
        p.exchange.add_realized_pnl(jh.estimate_PNL(q, p.entry_price, close_price, p.type))
        p.exchange.temp_reduced_amount[jh.base_asset(p.symbol)] += abs(q * close_price)
    _update_qty(p, 0, operation='set')
    p.entry_price = None
    closed_trade_service.close_trade(p)


def _mutating_reduce(p: Position, qty: float, price: float) -> None:
    if p.is_open is False:
        raise EmptyPosition('The position is closed.')
    qty = abs(qty)
    profit = jh.estimate_PNL(qty, p.entry_price, price, p.type)
    if p.exchange and p.exchange.uses_margin_accounting:
        p.exchange.add_realized_pnl(profit)
        p.exchange.temp_reduced_amount[jh.base_asset(p.symbol)] += abs(qty * price)
    if p.type == 'long':
        _update_qty(p, qty, operation='subtract')
    elif p.type == 'short':
        _update_qty(p, qty, operation='add')


def _mutating_increase(p: Position, qty: float, price: float) -> None:
    if not p.is_open:
        raise OpenPositionError('position must be already open in order to increase its size')
    qty = abs(qty)
    p.entry_price = jh.estimate_average_price(qty, price, p.qty, p.entry_price)
    if p.type == 'long':
        _update_qty(p, qty, operation='add')
    elif p.type == 'short':
        _update_qty(p, qty, operation='subtract')


def _mutating_open(p: Position, qty: float, price: float) -> None:
    if p.is_open:
        raise OpenPositionError('an already open position cannot be opened')
    p.entry_price = price
    p.exit_price = None
    _update_qty(p, qty, operation='set')
    p.opened_at = jh.now_to_timestamp()
    closed_trade_service.open_trade(p, None)


def on_executed_order(p: Position, order) -> None:
    qty = order.qty
    price = order.price
    if p.exchange and p.exchange.uses_margin_accounting:
        p.exchange.charge_fee(order.filled_qty * price)
    if p.qty == 0:
        _mutating_open(p, qty, price)
    elif sum_floats(p.qty, qty) == 0:
        _mutating_close(p, price)
    elif p.qty * qty > 0:
        if order.reduce_only:
            logger.info('Did not increase position because order is a reduce_only order')
        else:
            _mutating_increase(p, qty, price)
    elif p.qty * qty < 0:
        if abs(qty) > abs(p.qty):
            if order.reduce_only:
                logger.info('Executed order is bigger than the current position size but it is a reduce_only order '
                            f'so it just closes it. Order QTY: {qty}, Position QTY: {p.qty}')
                _mutating_close(p, price)
            else:
                logger.info('Executed order is big enough to not close, but flip the position type. '
                            f'Order QTY: {qty}, Position QTY: {p.qty}')
                diff = sum_floats(p.qty, qty)
                _mutating_close(p, price)
                _mutating_open(p, diff, price)
        else:
            _mutating_reduce(p, qty, price)
    if p.strategy:
        p.strategy._on_updated_position(order)
