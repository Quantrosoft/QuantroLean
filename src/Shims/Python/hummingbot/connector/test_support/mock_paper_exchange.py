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
"""MockPaperExchange: the paper exchange for tests and backtests. Its books are set from outside (a balanced book
around a mid price), it is always ready, and it registers itself as connector "mock_paper_exchange" with the
given fee schema (zero fees by default). Prices and amounts are cut to 1e-15 unless quantization params are set."""
from decimal import Decimal
from typing import List, Optional, Tuple

import numpy as np

from hummingbot.client.config.fee_overrides_config_map import fee_overrides_config_map, fee_overrides_dict
from hummingbot.client.settings import AllConnectorSettings, ConnectorSetting, ConnectorType
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.connector.exchange.paper_trade.paper_trade_exchange import PaperTradeExchange, QuantizationParams
from hummingbot.connector.exchange.paper_trade.trading_pair import TradingPair
from hummingbot.connector.test_support.mock_order_tracker import MockOrderTracker
from hummingbot.core.data_type.common import OrderType
from hummingbot.core.data_type.composite_order_book import CompositeOrderBook
from hummingbot.core.data_type.order_book_row import OrderBookRow
from hummingbot.core.data_type.trade_fee import TradeFeeSchema
from hummingbot.core.network_iterator import NetworkStatus

s_decimal_0 = Decimal("0")


class MockPaperExchange(PaperTradeExchange):
    def __init__(self, trade_fee_schema: Optional[TradeFeeSchema] = None):
        PaperTradeExchange.__init__(self, MockOrderTracker(), MockPaperExchange, exchange_name="mock")
        trade_fee_schema = trade_fee_schema or TradeFeeSchema(maker_percent_fee_decimal=Decimal("0"),
                                                              taker_percent_fee_decimal=Decimal("0"))
        AllConnectorSettings.get_connector_settings()[self.name] = ConnectorSetting(
            self.name, ConnectorType.Exchange, example_pair="", centralised=True, use_ethereum_wallet=False,
            trade_fee_schema=trade_fee_schema, config_keys={}, is_sub_domain=False, parent_name="",
            domain_parameter="", use_eth_gas_lookup=False)
        fee_overrides_config_map.update(fee_overrides_dict())

    def __getattr__(self, name):
        # [HB-CYTHON-NAME] hummingbot's MockPaperExchange is a compiled extension type: a missing attribute is
        # reported with the dotted type name. Subclasses written in Python report their plain name, as there.
        if type(self) is MockPaperExchange:
            raise AttributeError(f"'hummingbot.connector.test_support.mock_paper_exchange.MockPaperExchange' "
                                 f"object has no attribute '{name}'")
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    @property
    def name(self) -> str:
        return "mock_paper_exchange"

    @property
    def display_name(self) -> str:
        return self.name

    @property
    def ready(self):
        return True

    def split_trading_pair(self, trading_pair: str) -> Tuple[str, str]:
        return trading_pair.split("-")

    def new_empty_order_book(self, trading_pair: str):
        book = CompositeOrderBook()
        book.c_add_listener(self.ORDER_BOOK_TRADE_EVENT_TAG, self._order_book_trade_listener)
        base, quote = self.split_trading_pair(trading_pair)
        self._trading_pairs[trading_pair] = TradingPair(trading_pair, base, quote)
        self.order_book_tracker._order_books[trading_pair] = book

    def set_balanced_order_book(self, trading_pair: str, mid_price: float, min_price: float, max_price: float,
                                price_step_size: float, volume_step_size: float):
        self.c_set_balanced_order_book(trading_pair, mid_price, min_price, max_price, price_step_size,
                                       volume_step_size)

    def c_set_balanced_order_book(self, trading_pair: str, mid_price: float, min_price: float, max_price: float,
                                  price_step_size: float, volume_step_size: float):
        """a fresh book: levels every price_step_size from half a step off mid out to min / max price, the size
        growing by volume_step_size per level, all with update id 1"""
        mid_price, min_price, max_price = float(mid_price), float(min_price), float(max_price)
        price_step_size, volume_step_size = float(price_step_size), float(volume_step_size)
        bids, asks = [], []
        price = mid_price - price_step_size / 2
        size = volume_step_size
        while price >= min_price:
            bids.append(OrderBookRow(price, size, 1))
            price -= price_step_size
            size += volume_step_size
        price = mid_price + price_step_size / 2
        size = volume_step_size
        while price <= max_price:
            asks.append(OrderBookRow(price, size, 1))
            price += price_step_size
            size += volume_step_size
        book = CompositeOrderBook()
        book.apply_snapshot(bids, asks, 1)
        book.c_add_listener(self.ORDER_BOOK_TRADE_EVENT_TAG, self._order_book_trade_listener)
        base, quote = self.split_trading_pair(trading_pair)
        self._trading_pairs[trading_pair] = TradingPair(trading_pair, base, quote)
        self.order_book_tracker._order_books[trading_pair] = book

    def _quantum(self, value, precision_digits: int, decimals: int):
        decimals_quantum = Decimal(f"1e-{decimals}")
        if value > s_decimal_0:
            precision_quantum = Decimal(f"1e{np.ceil(np.log10(value)) - precision_digits}")
        else:
            precision_quantum = s_decimal_0
        return max(precision_quantum, decimals_quantum)

    def c_get_order_price_quantum(self, trading_pair: str, price):
        if trading_pair in self._quantization_params:
            q = self._quantization_params[trading_pair]
            return self._quantum(price, q.price_precision, q.price_decimals)
        return Decimal("1e-15")

    def c_get_order_size_quantum(self, trading_pair: str, order_size):
        if trading_pair in self._quantization_params:
            q = self._quantization_params[trading_pair]
            return self._quantum(order_size, q.order_size_precision, q.order_size_decimals)
        return Decimal("1e-15")

    def c_quantize_order_price(self, trading_pair: str, price):
        return ConnectorBase.c_quantize_order_price(self, trading_pair, price)

    def c_quantize_order_amount(self, trading_pair: str, amount, price=s_decimal_0):
        return ConnectorBase.c_quantize_order_amount(self, trading_pair, amount, price)

    def set_quantization_param(self, p: QuantizationParams):
        self._quantization_params[p.trading_pair] = p

    def supported_order_types(self) -> List[OrderType]:
        return [OrderType.LIMIT, OrderType.MARKET]

    def get_taker_order_type(self):
        return OrderType.MARKET

    def c_start(self, clock, timestamp: float):
        PaperTradeExchange.c_start(self, clock, timestamp)
        self._network_status = NetworkStatus.CONNECTED

    async def _check_network_loop(self):
        self._network_status = NetworkStatus.CONNECTED
