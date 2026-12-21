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
"""The connectors a hummingbot dev-2.12.0 installation knows, with their default fees: measured from its
connector folders (probe settings_table). Each row: name, connector type, example pair, centralised,
uses an ethereum wallet, is a sub domain, parent name, domain parameter, uses the eth gas lookup,
(percent fee token, maker percent, taker percent, buy fee taken from returns, maker flat fees, taker flat fees),
the name of its config map class."""

CONNECTORS = [
    ('binance_perpetual', 'Derivative', 'BTC-USDT', True, False, False, None, None, False, (None, '0.0002', '0.0004', True, (), ()), 'BinancePerpetualConfigMap'),
    ('binance_perpetual_testnet', 'Derivative', 'BTC-USDT', True, False, True, 'binance_perpetual', 'binance_perpetual_testnet', False, (None, '0.0002', '0.0004', False, (), ()), 'BinancePerpetualTestnetConfigMap'),
    ('bitget_perpetual', 'Derivative', 'BTC-USDT', True, False, False, None, None, False, (None, '0.00036', '0.001', False, (), ()), 'BitgetPerpetualConfigMap'),
    ('bitmart_perpetual', 'Derivative', 'BTC-USDT', True, False, False, None, None, False, (None, '0.0002', '0.0006', True, (), ()), 'BitmartPerpetualConfigMap'),
    ('bybit_perpetual', 'Derivative', 'BTC-USD', True, False, False, None, None, False, (None, '0.0006', '0.0001', False, (), ()), 'BybitPerpetualConfigMap'),
    ('bybit_perpetual_testnet', 'Derivative', 'BTC-USDT', True, False, True, 'bybit_perpetual', 'bybit_perpetual_testnet', False, (None, '-0.00025', '0.00075', False, (), ()), 'BybitPerpetualTestnetConfigMap'),
    ('derive_perpetual', 'Derivative', 'OP-USDC', False, False, False, None, None, False, (None, '0.01', '0.03', True, (), ()), 'DerivePerpetualConfigMap'),
    ('derive_perpetual_testnet', 'Derivative', 'BTC-USD', False, False, True, 'derive_perpetual', 'derive_perpetual_testnet', False, (None, '0', '0.00025', False, (), ()), 'DerivePerpetualTestnetConfigMap'),
    ('dydx_v4_perpetual', 'Derivative', 'BTC-USD', True, False, False, None, None, False, (None, '0.0001', '0.0005', False, (), ()), 'DydxV4PerpetualConfigMap'),
    ('gate_io_perpetual', 'Derivative', 'BTC-USDT', True, False, False, None, None, False, (None, '0.00015', '0.0005', False, (), ()), 'GateIOPerpetualConfigMap'),
    ('hyperliquid_perpetual', 'Derivative', 'BTC-USD', True, False, False, None, None, False, (None, '0', '0.00025', True, (), ()), 'HyperliquidPerpetualConfigMap'),
    ('hyperliquid_perpetual_testnet', 'Derivative', 'BTC-USD', True, False, True, 'hyperliquid_perpetual', 'hyperliquid_perpetual_testnet', False, (None, '0', '0.00025', False, (), ()), 'HyperliquidPerpetualTestnetConfigMap'),
    ('kucoin_perpetual', 'Derivative', 'XBT-USDT', True, False, False, None, None, False, ('USDT', '0.0002', '0.0006', False, (), ()), 'KucoinPerpetualConfigMap'),
    ('okx_perpetual', 'Derivative', 'BTC-USDT', True, False, False, None, None, False, (None, '0.0002', '0.0005', False, (), ()), 'OkxPerpetualConfigMap'),
    ('ascend_ex', 'Exchange', 'BTC-USDT', True, False, False, None, None, False, (None, '0.001', '0.001', False, (), ()), 'AscendExConfigMap'),
    ('binance', 'Exchange', 'ZRX-ETH', True, False, False, None, None, False, (None, '0.001', '0.001', True, (), ()), 'BinanceConfigMap'),
    ('bing_x', 'Exchange', 'AURA-USDT', True, False, False, None, None, False, (None, '0.001', '0.001', True, (), ()), 'BingXConfigMap'),
    ('bitget', 'Exchange', 'BTC-USDT', True, False, False, None, None, False, (None, '0.001', '0.001', False, (), ()), 'BitgetConfigMap'),
    ('bitmart', 'Exchange', 'ETH-USDT', True, False, False, None, None, False, (None, '0.0025', '0.0025', False, (), ()), 'BitmartConfigMap'),
    ('bitrue', 'Exchange', 'ETH-USDT', True, False, False, None, None, False, (None, '0.00098', '0.00098', True, (), ()), 'BitrueConfigMap'),
    ('bitstamp', 'Exchange', 'ZRX-ETH', True, False, False, None, None, False, (None, '0.1', '0.2', False, (), ()), 'BitstampConfigMap'),
    ('btc_markets', 'Exchange', 'BTC-AUD', True, False, False, None, None, False, (None, '0.0085', '0.0085', False, (), ()), 'BtcMarketsConfigMap'),
    ('bybit', 'Exchange', 'BTC-USDT', True, False, False, None, None, False, (None, '0.001', '0.001', False, (), ()), 'BybitConfigMap'),
    ('bybit_testnet', 'Exchange', 'BTC-USDT', True, False, True, 'bybit', 'bybit_testnet', False, (None, '0.001', '0.001', False, (), ()), 'BybitTestnetConfigMap'),
    ('coinbase_advanced_trade', 'Exchange', 'ZRX-ETH', True, False, False, None, None, False, (None, '0.004', '0.006', False, (), ()), 'CoinbaseAdvancedTradeConfigMap'),
    ('cube', 'Exchange', 'SOL-USDC', True, False, False, None, None, False, (None, '0.0004', '0.0008', True, (), ()), 'CubeConfigMap'),
    ('derive', 'Exchange', 'OP-USDC', False, False, False, None, None, False, (None, '0.01', '0.03', True, (), ()), 'DeriveConfigMap'),
    ('derive_testnet', 'Exchange', 'BTC-USD', False, False, True, 'derive', 'derive_testnet', False, (None, '0', '0.00025', False, (), ()), 'DeriveTestnetConfigMap'),
    ('dexalot', 'Exchange', 'AVAX-USDC', True, False, False, None, None, False, (None, '0.001', '0.0012', True, (), ()), 'DexalotConfigMap'),
    ('dexalot_testnet', 'Exchange', 'AVAX-USDC', True, False, True, 'dexalot', 'dexalot_testnet', False, (None, '0', '0.00025', False, (), ()), 'DexalotTestnetConfigMap'),
    ('foxbit', 'Exchange', 'BTC-BRL', True, False, False, None, None, False, (None, '0.001', '0.001', True, (), ()), 'FoxbitConfigMap'),
    ('gate_io', 'Exchange', 'BTC-USDT', True, False, False, None, None, False, (None, '0.002', '0.002', False, (), ()), 'GateIOConfigMap'),
    ('htx', 'Exchange', 'ETH-USDT', True, False, False, None, None, False, (None, '0.002', '0.002', True, (), ()), 'HtxConfigMap'),
    ('hyperliquid', 'Exchange', 'HYPE-USD', False, False, False, None, None, False, (None, '0', '0.00025', True, (), ()), 'HyperliquidConfigMap'),
    ('hyperliquid_testnet', 'Exchange', 'HYPE-USD', False, False, True, 'hyperliquid', 'hyperliquid_testnet', False, (None, '0', '0.00025', False, (), ()), 'HyperliquidTestnetConfigMap'),
    ('kraken', 'Exchange', 'ETH-USDC', True, False, False, None, None, False, (None, '0.0025', '0.004', False, (), ()), 'KrakenConfigMap'),
    ('kucoin', 'Exchange', 'ETH-USDT', True, False, False, None, None, False, (None, '0.001', '0.001', False, (), ()), 'KuCoinConfigMap'),
    ('kucoin_hft', 'Exchange', 'ETH-USDT', True, False, True, 'kucoin', 'hft', False, (None, '0.001', '0.001', False, (), ()), 'KuCoinHFTConfigMap'),
    ('mexc', 'Exchange', 'ZRX-ETH', True, False, False, None, None, False, (None, '0.0005', '0.0005', True, (), ()), 'MexcConfigMap'),
    ('ndax', 'Exchange', 'BTC-CAD', True, False, False, None, None, False, (None, '0.002', '0.002', False, (), ()), 'NdaxConfigMap'),
    ('ndax_testnet', 'Exchange', 'BTC-CAD', True, False, True, 'ndax', 'ndax_testnet', False, (None, '0.002', '0.002', False, (), ()), 'NdaxTestnetConfigMap'),
    ('okx', 'Exchange', 'BTC-USDT', True, False, False, None, None, False, (None, '0.0008', '0.001', False, (), ()), 'OKXConfigMap'),
    ('vertex', 'Exchange', 'WBTC-USDC', True, False, False, None, None, False, (None, '0.0', '0.0002', False, (), ()), 'VertexConfigMap'),
    ('vertex_testnet', 'Exchange', 'WBTC-USDC', True, False, True, 'vertex', 'vertex_testnet', False, (None, '0.0', '0.0002', False, (), ()), 'VertexTestnetConfigMap'),
    ('xrpl', 'Exchange', 'XRP-USD', True, False, False, None, None, False, (None, '0', '0', True, (), ()), 'XRPLConfigMap'),
]

STRATEGIES = ['amm_arb', 'avellaneda_market_making', 'cross_exchange_market_making', 'cross_exchange_mining', 'hedge', 'liquidity_mining', 'perpetual_market_making', 'pure_market_making', 'spot_perpetual_arbitrage']
