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
"""jesse.services.broker: the strategy's order helpers (market / limit / stop entries, position reductions)."""
import jesse.helpers as jh
from jesse.exceptions import InvalidStrategy, OrderNotAllowed


class Broker:
    def __init__(self, position, exchange: str, symbol: str, timeframe: str) -> None:
        self.position = position
        self.symbol = symbol
        self.timeframe = timeframe
        self.exchange = exchange
        from jesse.services.api import api
        api.initiate_driver(exchange)
        self.api = api

    @staticmethod
    def _validate_qty(qty: float) -> None:
        if qty == 0:
            raise InvalidStrategy('qty cannot be 0. \nRead more: '
                                  'https://jesse.trade/help/faq/i-keep-getting-invalidstrategy')

    def sell_at_market(self, qty: float):
        self._validate_qty(qty)
        return self.api.market_order(self.exchange, self.symbol, abs(qty), self.position.current_price, 'sell',
                                     reduce_only=False)

    def sell_at(self, qty: float, price: float):
        self._validate_qty(qty)
        if price < 0:
            raise ValueError('price cannot be negative.')
        return self.api.limit_order(self.exchange, self.symbol, abs(qty), price, 'sell', reduce_only=False)

    def buy_at_market(self, qty: float):
        self._validate_qty(qty)
        return self.api.market_order(self.exchange, self.symbol, abs(qty), self.position.current_price, 'buy',
                                     reduce_only=False)

    def buy_at(self, qty: float, price: float):
        self._validate_qty(qty)
        if price < 0:
            raise ValueError('price cannot be negative.')
        return self.api.limit_order(self.exchange, self.symbol, abs(qty), price, 'buy', reduce_only=False)

    def reduce_position_at(self, qty: float, price: float, current_price: float):
        self._validate_qty(qty)
        qty = abs(qty)
        if price < 0:
            raise ValueError(f'order price cannot be negative. You passed {price}')
        if self.position.is_close:
            raise OrderNotAllowed('Cannot submit a reduce_position order when there is no open position')
        ptype = self.position.type
        side = jh.opposite_side(jh.type_to_side(ptype))
        if jh.is_price_near(price, current_price):
            return self.api.market_order(self.exchange, self.symbol, qty, price, side, reduce_only=True)
        if (side == 'sell' and ptype == 'long' and price > current_price) or (
                side == 'buy' and ptype == 'short' and price < current_price):
            return self.api.limit_order(self.exchange, self.symbol, qty, price, side, reduce_only=True)
        if (side == 'sell' and ptype == 'long' and price < current_price) or (
                side == 'buy' and ptype == 'short' and price > current_price):
            return self.api.stop_order(self.exchange, self.symbol, abs(qty), price, side, reduce_only=True)
        raise OrderNotAllowed("This order doesn't seem to be for reducing the position.")

    def start_profit_at(self, side: str, qty: float, price: float):
        self._validate_qty(qty)
        if price < 0:
            raise ValueError('price cannot be negative.')
        cp = self.position.current_price
        if side == 'buy' and price < cp:
            raise OrderNotAllowed(f'A buy start_profit({price}) order must have a price higher than '
                                  f'current_price({cp}).')
        if side == 'sell' and price > cp:
            raise OrderNotAllowed(f'A sell start_profit({price}) order must have a price lower than '
                                  f'current_price({cp}).')
        return self.api.stop_order(self.exchange, self.symbol, abs(qty), price, side, reduce_only=False)

    def cancel_all_orders(self) -> bool:
        return self.api.cancel_all_orders(self.exchange, self.symbol)

    def cancel_order(self, order_id: str) -> bool:
        return self.api.cancel_order(self.exchange, self.symbol, order_id)
