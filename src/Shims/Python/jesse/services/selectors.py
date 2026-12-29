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
"""[OLDER-JESSE] what strategies of older jesse editions ask for by function: the routes, the orders, the candle of now"""
from jesse.routes import router
from jesse.store import store


def get_all_trading_routes() -> list:
    return router.routes


def get_all_routes() -> list:
    return router.routes + router.data_routes


def get_trading_route(exchange: str, symbol: str):
    return next((r for r in router.routes if r.exchange == exchange and r.symbol == symbol), None)


def get_current_candle(exchange: str, symbol: str, timeframe: str):
    return store.candles.get_current_candle(exchange, symbol, timeframe)


def get_current_price(exchange: str, symbol: str) -> float:
    return get_current_candle(exchange, symbol, "1m")[2]


def get_position(exchange: str, symbol: str):
    return store.positions.get_position(exchange, symbol)


def get_time() -> int:
    return store.app.time
