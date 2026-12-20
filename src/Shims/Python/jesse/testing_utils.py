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
"""jesse.testing_utils: the helpers of jesse's own unit tests. Their backtests go through jesse's dashboard
backtest (backtest_mode.run), which the shim does not offer: they raise NotImplementedError. The candle helpers and
set_up work as in jesse."""
import jesse.helpers as jh
from jesse.config import config, reset_config
from jesse.enums import exchanges
from jesse.factories import candles_from_close_prices


def _btc(rows) -> dict:
    return {jh.key(exchanges.SANDBOX, 'BTC-USDT'): {'exchange': exchanges.SANDBOX, 'symbol': 'BTC-USDT',
                                                    'candles': candles_from_close_prices(rows)}}


def get_btc_and_eth_candles():
    candles = _btc(range(101, 200))
    candles[jh.key(exchanges.SANDBOX, 'ETH-USDT')] = {'exchange': exchanges.SANDBOX, 'symbol': 'ETH-USDT',
                                                      'candles': candles_from_close_prices(range(1, 100))}
    return candles


def get_btc_candles(candles_count=100):
    return _btc(range(1, candles_count))


def get_downtrend_candles(candles_count=100):
    return _btc(range(candles_count, 10, -1))


def set_up(is_futures_trading=True, leverage=1, leverage_mode='cross', fee=0):
    reset_config()
    sandbox = config['env']['exchanges'][exchanges.SANDBOX]
    sandbox['balance'] = 10_000
    sandbox['fee'] = fee
    if is_futures_trading:
        sandbox['type'] = 'futures'
        sandbox['futures_leverage_mode'] = leverage_mode
        sandbox['futures_leverage'] = leverage
    else:
        sandbox['type'] = 'spot'


def _no_run(*args, **kwargs):
    raise NotImplementedError('jesse shim: backtest_mode.run (the dashboard backtest jesse\'s unit-test helpers use) '
                              'is not offered; jesse.research.backtest is')


single_route_backtest = two_routes_backtest = two_data_routes_backtest = _no_run
