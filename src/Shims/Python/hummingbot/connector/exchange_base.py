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
"""ExchangeBase: a connector with order books - prices, volumes and order types an exchange offers."""
import asyncio
from decimal import Decimal
from typing import Dict, Iterator, List, Mapping, Optional

from hummingbot.connector.budget_checker import BudgetChecker
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.core.data_type.common import OrderType, PriceType, TradeType
from hummingbot.core.data_type.limit_order import LimitOrder
from hummingbot.core.data_type.order_book import OrderBook
from hummingbot.core.data_type.order_book_query_result import ClientOrderBookQueryResult
from hummingbot.core.data_type.order_book_row import ClientOrderBookRow
from hummingbot.core.data_type.trade_fee import AddedToCostTradeFee
from hummingbot.core.utils.async_utils import safe_gather

s_float_NaN = float("nan")
s_decimal_NaN = Decimal("nan")
s_decimal_0 = Decimal(0)


def _dec(value) -> Decimal:
    return Decimal(str(value))


class ExchangeBase(ConnectorBase):
    def __init__(self, balance_asset_limit: Optional[Dict[str, Dict[str, Decimal]]] = None,
                 rate_limits_share_pct: Decimal = Decimal("100")):
        super().__init__(balance_asset_limit)
        self._order_book_tracker = None
        self._budget_checker = BudgetChecker(exchange=self)
        self._trading_pair_symbol_map: Optional[Mapping[str, str]] = None
        self._mapping_initialization_lock = asyncio.Lock()

    @staticmethod
    def convert_from_exchange_trading_pair(exchange_trading_pair: str) -> Optional[str]:
        return exchange_trading_pair

    @staticmethod
    def convert_to_exchange_trading_pair(hb_trading_pair: str) -> str:
        return hb_trading_pair

    @property
    def order_books(self) -> Dict[str, OrderBook]:
        raise NotImplementedError

    @property
    def limit_orders(self) -> List[LimitOrder]:
        raise NotImplementedError

    @property
    def budget_checker(self) -> BudgetChecker:
        return self._budget_checker

    @property
    def order_book_tracker(self):
        return self._order_book_tracker

    async def trading_pair_symbol_map(self):
        if not self.trading_pair_symbol_map_ready():
            async with self._mapping_initialization_lock:
                if not self.trading_pair_symbol_map_ready():
                    await self._initialize_trading_pair_symbol_map()
        if self._trading_pair_symbol_map:
            return self._trading_pair_symbol_map
        from bidict import bidict
        return bidict()

    def trading_pair_symbol_map_ready(self):
        return self._trading_pair_symbol_map is not None and len(self._trading_pair_symbol_map) > 0

    async def all_trading_pairs(self) -> List[str]:
        return list((await self.trading_pair_symbol_map()).values())

    async def exchange_symbol_associated_to_pair(self, trading_pair: str) -> str:
        return (await self.trading_pair_symbol_map()).inverse[trading_pair]

    async def trading_pair_associated_to_exchange_symbol(self, symbol: str) -> str:
        return (await self.trading_pair_symbol_map())[symbol]

    async def get_last_traded_prices(self, trading_pairs: List[str]) -> Dict[str, float]:
        results = await safe_gather(*[self._get_last_traded_price(trading_pair=p) for p in trading_pairs])
        return dict(zip(trading_pairs, results))

    def get_mid_price(self, trading_pair: str) -> Decimal:
        return (self.get_price(trading_pair, True) + self.get_price(trading_pair, False)) / Decimal("2")

    def c_buy(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_NaN, kwargs={}):
        return self.buy(trading_pair, amount, order_type, price, **kwargs)

    def c_sell(self, trading_pair: str, amount, order_type=OrderType.MARKET, price=s_decimal_NaN, kwargs={}):
        return self.sell(trading_pair, amount, order_type, price, **kwargs)

    def c_cancel(self, trading_pair: str, client_order_id: str):
        return self.cancel(trading_pair, client_order_id)

    def c_stop_tracking_order(self, order_id: str):
        raise NotImplementedError

    def c_get_fee(self, base_currency, quote_currency, order_type, order_side, amount, price, is_maker=None):
        return self.get_fee(base_currency, quote_currency, order_type, order_side, amount, price, is_maker)

    def c_get_order_book(self, trading_pair: str) -> OrderBook:
        return self.get_order_book(trading_pair)

    def c_get_price(self, trading_pair: str, is_buy: bool):
        """best ask (buy) or best bid (sell) of the book, quantized; NaN with a warning on an empty side"""
        book = self.c_get_order_book(trading_pair)
        try:
            top = _dec(book.c_get_price(is_buy))
        except EnvironmentError:
            self.logger().warning(f"{'Ask' if is_buy else 'Bid'} orderbook for {trading_pair} is empty.")
            return s_decimal_NaN
        return self.c_quantize_order_price(trading_pair, top)

    def c_get_vwap_for_volume(self, trading_pair: str, is_buy: bool, volume) -> ClientOrderBookQueryResult:
        r = self.c_get_order_book(trading_pair).c_get_vwap_for_volume(is_buy, float(volume))
        return ClientOrderBookQueryResult(s_decimal_NaN, _dec(r.query_volume), _dec(r.result_price),
                                          _dec(r.result_volume))

    def c_get_price_for_quote_volume(self, trading_pair: str, is_buy: bool, volume) -> ClientOrderBookQueryResult:
        r = self.c_get_order_book(trading_pair).c_get_price_for_quote_volume(is_buy, float(volume))
        return ClientOrderBookQueryResult(s_decimal_NaN, _dec(r.query_volume), _dec(r.result_price),
                                          _dec(r.result_volume))

    def c_get_price_for_volume(self, trading_pair: str, is_buy: bool, volume) -> ClientOrderBookQueryResult:
        r = self.c_get_order_book(trading_pair).c_get_price_for_volume(is_buy, float(volume))
        return ClientOrderBookQueryResult(s_decimal_NaN, _dec(r.query_volume), _dec(r.result_price),
                                          _dec(r.result_volume))

    def c_get_quote_volume_for_base_amount(self, trading_pair: str, is_buy: bool,
                                           base_amount) -> ClientOrderBookQueryResult:
        r = self.c_get_order_book(trading_pair).c_get_quote_volume_for_base_amount(is_buy, float(base_amount))
        return ClientOrderBookQueryResult(s_decimal_NaN, _dec(r.query_volume), s_decimal_NaN, _dec(r.result_volume))

    def c_get_volume_for_price(self, trading_pair: str, is_buy: bool, price) -> ClientOrderBookQueryResult:
        r = self.c_get_order_book(trading_pair).c_get_volume_for_price(is_buy, float(price))
        return ClientOrderBookQueryResult(_dec(r.query_price), s_decimal_NaN, _dec(r.result_price),
                                          _dec(r.result_volume))

    def c_get_quote_volume_for_price(self, trading_pair: str, is_buy: bool, price) -> ClientOrderBookQueryResult:
        # the original answers this with the base volume query as well
        r = self.c_get_order_book(trading_pair).c_get_volume_for_price(is_buy, float(price))
        return ClientOrderBookQueryResult(_dec(r.query_price), s_decimal_NaN, _dec(r.result_price),
                                          _dec(r.result_volume))

    def order_book_bid_entries(self, trading_pair) -> Iterator[ClientOrderBookRow]:
        for e in self.c_get_order_book(trading_pair).bid_entries():
            yield ClientOrderBookRow(_dec(e.price), _dec(e.amount), e.update_id)

    def order_book_ask_entries(self, trading_pair) -> Iterator[ClientOrderBookRow]:
        for e in self.c_get_order_book(trading_pair).ask_entries():
            yield ClientOrderBookRow(_dec(e.price), _dec(e.amount), e.update_id)

    def get_vwap_for_volume(self, trading_pair: str, is_buy: bool, volume: Decimal):
        return self.c_get_vwap_for_volume(trading_pair, is_buy, volume)

    def get_price_for_quote_volume(self, trading_pair: str, is_buy: bool, volume: Decimal):
        return self.c_get_price_for_quote_volume(trading_pair, is_buy, volume)

    def get_price_for_volume(self, trading_pair: str, is_buy: bool, volume: Decimal):
        return self.c_get_price_for_volume(trading_pair, is_buy, volume)

    def get_quote_volume_for_base_amount(self, trading_pair: str, is_buy: bool, base_amount: Decimal):
        return self.c_get_quote_volume_for_base_amount(trading_pair, is_buy, base_amount)

    def get_volume_for_price(self, trading_pair: str, is_buy: bool, price: Decimal):
        return self.c_get_volume_for_price(trading_pair, is_buy, price)

    def get_quote_volume_for_price(self, trading_pair: str, is_buy: bool, price: Decimal):
        return self.c_get_quote_volume_for_price(trading_pair, is_buy, price)

    def get_price(self, trading_pair: str, is_buy: bool) -> Decimal:
        return self.c_get_price(trading_pair, is_buy)

    def buy(self, trading_pair: str, amount: Decimal, order_type=OrderType.MARKET, price: Decimal = s_decimal_NaN,
            **kwargs) -> str:
        raise NotImplementedError

    def sell(self, trading_pair: str, amount: Decimal, order_type=OrderType.MARKET, price: Decimal = s_decimal_NaN,
             **kwargs) -> str:
        raise NotImplementedError

    def cancel(self, trading_pair: str, client_order_id: str):
        raise NotImplementedError

    def get_order_book(self, trading_pair: str) -> OrderBook:
        raise NotImplementedError

    def get_fee(self, base_currency: str, quote_currency: str, order_type: OrderType, order_side: TradeType,
                amount: Decimal, price: Decimal = s_decimal_NaN,
                is_maker: Optional[bool] = None) -> AddedToCostTradeFee:
        raise NotImplementedError

    def get_order_price_quantum(self, trading_pair: str, price: Decimal) -> Decimal:
        return self.c_get_order_price_quantum(trading_pair, price)

    def get_order_size_quantum(self, trading_pair: str, order_size: Decimal) -> Decimal:
        return self.c_get_order_size_quantum(trading_pair, order_size)

    def quantize_order_price(self, trading_pair: str, price: Decimal) -> Decimal:
        return self.c_quantize_order_price(trading_pair, price)

    def quantize_order_amount(self, trading_pair: str, amount: Decimal) -> Decimal:
        return self.c_quantize_order_amount(trading_pair, amount)

    def supported_order_types(self):
        return [OrderType.LIMIT, OrderType.MARKET]

    def get_maker_order_type(self):
        types = self.supported_order_types()
        if OrderType.LIMIT_MAKER in types:
            return OrderType.LIMIT_MAKER
        if OrderType.LIMIT in types:
            return OrderType.LIMIT
        raise Exception("There is no maker order type supported by this exchange.")

    def get_taker_order_type(self):
        types = self.supported_order_types()
        if OrderType.MARKET in types:
            return OrderType.MARKET
        if OrderType.LIMIT in types:
            return OrderType.LIMIT
        raise Exception("There is no taker order type supported by this exchange.")

    def get_price_by_type(self, trading_pair: str, price_type: PriceType) -> Decimal:
        if price_type is PriceType.BestBid:
            return self.c_get_price(trading_pair, False)
        if price_type is PriceType.BestAsk:
            return self.c_get_price(trading_pair, True)
        if price_type is PriceType.MidPrice:
            return (self.c_get_price(trading_pair, True) + self.c_get_price(trading_pair, False)) / Decimal("2")
        if price_type is PriceType.LastTrade:
            return Decimal(self.c_get_order_book(trading_pair).last_trade_price)
        return None

    async def get_quote_price(self, trading_pair: str, is_buy: bool, amount: Decimal) -> Decimal:
        return _dec(self.get_vwap_for_volume(trading_pair, is_buy, amount).result_price)

    async def get_order_price(self, trading_pair: str, is_buy: bool, amount: Decimal) -> Decimal:
        return _dec(self.get_price_for_volume(trading_pair, is_buy, amount).result_price)

    async def _initialize_trading_pair_symbol_map(self):
        raise NotImplementedError

    def _set_trading_pair_symbol_map(self, trading_pair_and_symbol_map: Optional[Mapping[str, str]]):
        self._trading_pair_symbol_map = trading_pair_and_symbol_map

    def _set_order_book_tracker(self, order_book_tracker):
        self._order_book_tracker = order_book_tracker

    async def _get_last_traded_price(self, trading_pair: str) -> float:
        raise NotImplementedError
