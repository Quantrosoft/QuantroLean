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
"""jesse.routes: the router holding trading routes and data routes; initiate() fills config['app'].

The considering_* / trading_* entries are tuples built from sets, so their order follows Python's string hashing
like jesse's."""
from typing import Any, Dict, List

import jesse.helpers as jh
from jesse import exceptions
from jesse.config import config


class RouterClass:
    def __init__(self) -> None:
        self.routes = []
        self.data_routes = []

    def _reset(self) -> None:
        self.routes = []
        self.data_routes = []

    def initiate(self, routes: list, data_routes: list = None):
        self.set_routes(routes)
        self.set_data_routes(data_routes or [])
        pairs = set()
        for r in self.routes:
            pairs.add((r.exchange, r.symbol))
            if sum(o.exchange == r.exchange and o.symbol == r.symbol for o in self.routes) != 1:
                raise exceptions.InvalidRoutes(
                    'each exchange-symbol pair can be traded only once. \nMore info: '
                    'https://docs.jesse.trade/docs/routes.html#trading-multiple-routes')
        if self.routes:
            quote = jh.quote_asset(self.routes[0].symbol)
            for r in self.routes:
                if jh.quote_asset(r.symbol) != quote:
                    raise exceptions.InvalidRoutes('All trading routes must have the same quote asset.')
        t_ex = {r.exchange for r in self.routes}
        t_tf = {r.timeframe for r in self.routes}
        t_sym = {r.symbol for r in self.routes}
        c_ex, c_tf, c_sym = set(t_ex), set(t_tf), set(t_sym)
        for d in self.data_routes:
            pairs.add((d.exchange, d.symbol))
            c_ex.add(d.exchange)
            c_sym.add(d.symbol)
            c_tf.add(d.timeframe)
        c_tf.add('1m')
        app = config['app']
        app['considering_candles'] = tuple(pairs)
        app['considering_exchanges'] = tuple(c_ex)
        app['considering_symbols'] = tuple(c_sym)
        app['considering_timeframes'] = tuple(c_tf)
        app['trading_exchanges'] = tuple(t_ex)
        app['trading_symbols'] = tuple(t_sym)
        app['trading_timeframes'] = tuple(t_tf)

    def set_routes(self, routes: List[Any]) -> None:
        from jesse.models.Route import Route
        self._reset()
        for r in routes:
            if isinstance(r["strategy"], str) and not jh.file_exists(f'strategies/{r["strategy"]}/__init__.py'):
                raise exceptions.InvalidRoutes(f'A strategy with the name of "{r["strategy"]}" could not be found.')
            self.routes.append(Route(r["exchange"], r["symbol"], r["timeframe"], r["strategy"], None))

    def set_data_routes(self, routes: List[Dict[str, str]]) -> None:
        from jesse.models.Route import Route
        self.data_routes = [Route(r['exchange'], r['symbol'], r['timeframe'], None, None) for r in routes]

    @property
    def formatted_routes(self) -> list:
        return [{'exchange': r.exchange, 'symbol': r.symbol, 'timeframe': r.timeframe, 'strategy': r.strategy_name}
                for r in self.routes]

    @property
    def formatted_data_routes(self) -> list:
        return [{'exchange': r.exchange, 'symbol': r.symbol, 'timeframe': r.timeframe} for r in self.data_routes]

    @property
    def all_formatted_routes(self) -> list:
        return self.formatted_routes + self.formatted_data_routes

    @property
    def trading_routes_count(self) -> int:
        return len(self.routes)

    @property
    def data_routes_count(self) -> int:
        return len(self.data_routes)

    @property
    def all_routes_count(self) -> int:
        return self.trading_routes_count + self.data_routes_count


router = RouterClass()
