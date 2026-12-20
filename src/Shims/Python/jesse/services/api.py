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
"""jesse.services.api: routes order calls to the exchange driver - in a backtest the Sandbox of every exchange.

The driver table lives for the process, like jesse's module-level api object."""
from jesse.exchanges import Sandbox


class API:
    def __init__(self) -> None:
        self.drivers = {}

    def reset_drivers(self) -> None:
        self.drivers.clear()

    def initiate_driver(self, exchange_name: str) -> None:
        if exchange_name not in self.drivers:
            self.drivers[exchange_name] = Sandbox(exchange_name)

    def _driver(self, exchange):
        d = self.drivers.get(exchange)
        if d is None:
            from jesse.services import logger
            logger.info(f'Exchange "{exchange}" driver not initiated yet. Trying again in the next candle')
        return d

    def market_order(self, exchange, symbol, qty, current_price, side, reduce_only):
        d = self._driver(exchange)
        return None if d is None else d.market_order(symbol, qty, current_price, side, reduce_only)

    def limit_order(self, exchange, symbol, qty, price, side, reduce_only):
        d = self._driver(exchange)
        return None if d is None else d.limit_order(symbol, qty, price, side, reduce_only)

    def stop_order(self, exchange, symbol, qty, price, side, reduce_only):
        d = self._driver(exchange)
        return None if d is None else d.stop_order(symbol, qty, price, side, reduce_only)

    def cancel_all_orders(self, exchange, symbol):
        d = self._driver(exchange)
        return False if d is None else d.cancel_all_orders(symbol)

    def cancel_order(self, exchange, symbol, order_id):
        d = self._driver(exchange)
        return False if d is None else d.cancel_order(symbol, order_id)

    def holds_unfilled_market_order(self, exchange, order) -> bool:
        return False


api = API()
