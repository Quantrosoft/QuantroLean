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
"""jesse.info: per-exchange defaults (fee, account type, settlement currency, annualization, backtest support)."""
from jesse.enums import exchanges as ex
from jesse.enums import timeframes as tf

# name: (fee, type, annualization, backtesting, extra fields)
_TABLE = [
    (ex.KUCOIN_SPOT, 0.001, 'spot', 365, True, {}),
    (ex.KUCOIN_USDT_PERPETUAL, 0.0006, 'futures', 365, True, {'settlement_currency': 'USDT'}),
    (ex.BYBIT_USDT_PERPETUAL, 0.00055, 'futures', 365, True, {'settlement_currency': 'USDT'}),
    (ex.BYBIT_USDT_PERPETUAL_TESTNET, 0.00055, 'futures', 365, False, {'settlement_currency': 'USDT'}),
    (ex.BYBIT_USDC_PERPETUAL, 0.00055, 'futures', 365, True, {'settlement_currency': 'USDC'}),
    (ex.BYBIT_USDC_PERPETUAL_TESTNET, 0.00055, 'futures', 365, False, {'settlement_currency': 'USDC'}),
    (ex.BYBIT_SPOT, 0.001, 'spot', 365, True, {}),
    (ex.BYBIT_SPOT_TESTNET, 0.001, 'spot', 365, False, {}),
    (ex.BITFINEX_SPOT, 0.002, 'spot', 365, True, {}),
    (ex.BINANCE_SPOT, 0.001, 'spot', 365, True, {}),
    (ex.BINANCE_US_SPOT, 0.001, 'spot', 365, True, {}),
    (ex.BINANCE_PERPETUAL_FUTURES, 0.0004, 'futures', 365, True, {}),
    (ex.BINANCE_PERPETUAL_FUTURES_TESTNET, 0.0004, 'futures', 365, False, {}),
    (ex.COINBASE_SPOT, 0.0003, 'spot', 365, True, {}),
    (ex.APEX_OMNI_PERPETUAL_TESTNET, 0.0005, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.APEX_OMNI_PERPETUAL, 0.0005, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.GATE_USDT_PERPETUAL, 0.0005, 'futures', 365, True, {}),
    (ex.GATE_SPOT, 0.0005, 'spot', 365, False, {}),
    (ex.FTX_PERPETUAL_FUTURES, 0.0006, 'futures', 365, False, {}),
    (ex.FTX_SPOT, 0.0007, 'spot', 365, False, {}),
    (ex.FTX_US_SPOT, 0.002, 'spot', 365, False, {}),
    (ex.BITGET_USDT_PERPETUAL_TESTNET, 0.0006, 'futures', 365, False, {}),
    (ex.BITGET_USDT_PERPETUAL, 0.0006, 'futures', 365, False, {}),
    (ex.BITGET_SPOT, 0.0006, 'spot', 365, False, {}),
    (ex.DYDX_PERPETUAL, 0.0005, 'futures', 365, False, {}),
    (ex.DYDX_PERPETUAL_TESTNET, 0.0005, 'futures', 365, False, {}),
    (ex.HYPERLIQUID_PERPETUAL, 0.0001, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.HYPERLIQUID_PERPETUAL_TESTNET, 0.0001, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.LIGHTER_PERPETUAL, 0.0, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.LIGHTER_PERPETUAL_TESTNET, 0.0, 'futures', 365, False, {'local_candle_generation': 'unsupported'}),
    (ex.KRAKEN_SPOT, 0.0026, 'spot', 365, False, {}),
    (ex.KRAKEN_PERPETUAL, 0.0005, 'futures', 365, True, {}),
    (ex.KRAKEN_PERPETUAL_TESTNET, 0.0005, 'futures', 365, False, {}),
    (ex.ALPACA_STOCKS_CASH, 0.0, 'spot', 252, False, {'local_candle_generation': 'required'}),
    (ex.ALPACA_STOCKS_MARGIN, 0.0, 'margin', 252, False, {'local_candle_generation': 'required'}),
    (ex.ALPACA_STOCKS_CASH_PAPER, 0.0, 'spot', 252, False, {'local_candle_generation': 'required'}),
    (ex.ALPACA_STOCKS_MARGIN_PAPER, 0.0, 'margin', 252, False, {'local_candle_generation': 'required'}),
    (ex.CUSTOM_DATA, 0.0004, 'futures', 252, True, {}),
    (ex.MASSIVE_STOCKS, 0.0, 'spot', 252, True, {}),
    (ex.MASSIVE_CURRENCIES, 0.0, 'spot', 252, True, {}),
    (ex.MASSIVE_INDICES, 0.0, 'spot', 252, True, {}),
    (ex.MASSIVE_FUTURES, 0.0, 'spot', 252, True, {}),
    (ex.FMP_STOCKS, 0.0, 'spot', 252, True, {}),
    (ex.FMP_CURRENCIES, 0.0, 'spot', 252, True, {}),
    (ex.FMP_INDICES, 0.0, 'spot', 252, True, {}),
    (ex.FMP_COMMODITIES, 0.0, 'spot', 252, True, {}),
]

_MODEL = {'spot': 'spot', 'futures': 'perpetual_futures', 'margin': 'margin'}

exchange_info = {}
for _name, _fee, _type, _ann, _bt, _extra in _TABLE:
    exchange_info[_name] = dict(name=_name, fee=_fee, type=_type, annualization=_ann,
                                simulation_model=_MODEL[_type], modes={'backtesting': _bt, 'live_trading': False},
                                **_extra)

backtesting_exchanges = sorted(k for k, v in exchange_info.items() if v['modes']['backtesting'])
live_trading_exchanges = []
jesse_supported_timeframes = [tf.MINUTE_1, tf.MINUTE_3, tf.MINUTE_5, tf.MINUTE_15, tf.MINUTE_30, tf.MINUTE_45,
                              tf.HOUR_1, tf.HOUR_2, tf.HOUR_3, tf.HOUR_4, tf.HOUR_6, tf.HOUR_8, tf.HOUR_12, tf.DAY_1]
