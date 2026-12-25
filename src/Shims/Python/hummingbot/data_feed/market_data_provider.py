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
"""MarketDataProvider: one place for a V2 strategy's market data - the candle feeds (one per connector, pair and
interval; a feed with more records is reused), the connectors' order books, prices, balances and trading rules,
and rates from the RateOracle. A connector the strategy did not get is looked up as a public-data connector; the
shim has no exchange connections, so that lookup fails as it does in hummingbot for an unknown name."""
import asyncio
import logging
import time
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import pandas as pd

from hummingbot.client.settings import AllConnectorSettings
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.core.data_type.common import GroupedSetDict, LazyDict, PriceType
from hummingbot.core.data_type.order_book_query_result import OrderBookQueryResult
from hummingbot.core.rate_oracle.rate_oracle import RateOracle
from hummingbot.core.utils.async_utils import safe_ensure_future
from hummingbot.data_feed.candles_feed.candles_factory import CandlesFactory
from hummingbot.data_feed.candles_feed.data_types import CandlesConfig
from hummingbot.strategy_v2.executors.data_types import ConnectorPair


class MarketDataProvider:
    _logger = None
    gateway_price_provider_by_chain: Dict = {"ethereum": "uniswap/router", "solana": "jupiter/router"}

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, connectors: Dict[str, ConnectorBase], rates_update_interval: int = 60):
        self.candles_feeds = {}
        self.connectors = connectors
        self._rates_update_task = None
        self._rates_update_interval = rates_update_interval
        self._rates = {}
        self._non_trading_connectors = LazyDict[str, ConnectorBase](self._create_non_trading_connector)
        self._non_trading_connectors_started: Dict[str, bool] = {}
        self._rates_required = GroupedSetDict[str, ConnectorPair]()
        self.conn_settings = AllConnectorSettings.get_connector_settings()

    def stop(self):
        for feed in self.candles_feeds.values():
            feed.stop()
        if self._rates_update_task:
            self._rates_update_task.cancel()
            self._rates_update_task = None
        self.candles_feeds.clear()
        self._rates_required.clear()
        for connector in self._non_trading_connectors.values():
            safe_ensure_future(connector.stop_network())
        self._non_trading_connectors.clear()
        self._non_trading_connectors_started.clear()

    @property
    def ready(self) -> bool:
        return (all(c.ready for c in self.connectors.values())
                and all(f.ready for f in self.candles_feeds.values()))

    def time(self):
        return time.time()

    def initialize_rate_sources(self, connector_pairs: List[ConnectorPair]):
        for cp in connector_pairs:
            self._rates_required.add_or_update(cp.connector_name, cp)
        if not self._rates_update_task:
            self._rates_update_task = safe_ensure_future(self.update_rates_task())

    def remove_rate_sources(self, connector_pairs: List[ConnectorPair]):
        for cp in connector_pairs:
            self._rates_required.remove(cp.connector_name, cp)
        if len(self._rates_required) == 0 and self._rates_update_task:
            self._rates_update_task.cancel()
            self._rates_update_task = None

    async def update_rates_task(self):
        """the last traded price of every required pair goes to the RateOracle, each rates_update_interval"""
        try:
            while True:
                if len(self._rates_required) == 0:
                    break
                rate_oracle = RateOracle.get_instance()
                for connector, pairs in self._rates_required.items():
                    if "/" in connector or "gateway" in connector:
                        self.logger().warning(f"Error preparing price request for {connector}: no gateway in a "
                                              f"backtest")
                        continue
                    try:
                        instance = self._non_trading_connectors[connector]
                        prices = await self._safe_get_last_traded_prices(
                            connector=instance, trading_pairs=[p.trading_pair for p in pairs])
                        for pair, rate in prices.items():
                            rate_oracle.set_price(pair, rate)
                    except Exception as e:
                        self.logger().error(f"Error fetching prices from {connector}: {e}", exc_info=True)
                await asyncio.sleep(self._rates_update_interval)
        except asyncio.CancelledError:
            raise
        finally:
            self._rates_update_task = None

    def initialize_candles_feed(self, config: CandlesConfig):
        self.get_candles_feed(config)

    def initialize_candles_feed_list(self, config_list: List[CandlesConfig]):
        for config in config_list:
            self.get_candles_feed(config)

    def get_candles_feed(self, config: CandlesConfig):
        key = self._generate_candle_feed_key(config)
        existing = self.candles_feeds.get(key)
        if existing and existing.max_records >= config.max_records:
            return existing
        if existing and hasattr(existing, 'stop'):
            existing.stop()
        feed = CandlesFactory.get_candle(config)
        self.candles_feeds[key] = feed
        if hasattr(feed, 'start'):
            feed.start()
        return feed

    @staticmethod
    def _generate_candle_feed_key(config: CandlesConfig) -> str:
        return f"{config.connector}_{config.trading_pair}_{config.interval}"

    def stop_candle_feed(self, config: CandlesConfig):
        key = self._generate_candle_feed_key(config)
        feed = self.candles_feeds.get(key)
        if feed and hasattr(feed, 'stop'):
            feed.stop()
            del self.candles_feeds[key]

    def get_connector(self, connector_name: str) -> ConnectorBase:
        connector = self.connectors.get(connector_name)
        if not connector:
            raise ValueError(f"Connector {connector_name} not found.")
        return connector

    def get_connector_with_fallback(self, connector_name: str) -> ConnectorBase:
        connector = self.connectors.get(connector_name)
        if connector:
            return connector
        return self.get_non_trading_connector(connector_name)

    def get_non_trading_connector(self, connector_name: str):
        return self._non_trading_connectors[connector_name]

    def _create_non_trading_connector(self, connector_name: str):
        if connector_name in self.connectors:   # in a backtest the exchange of the run is the only source there is
            return self.connectors[connector_name]
        if self.conn_settings.get(connector_name) is None:
            self.logger().error(f"Connector {connector_name} not found")
            raise ValueError(f"Connector {connector_name} not found")
        raise ValueError(f"Connector {connector_name} has no public data connection in a backtest")

    def get_balance(self, connector_name: str, asset: str):
        return self.get_connector(connector_name).get_balance(asset)

    def get_available_balance(self, connector_name: str, asset: str):
        return self.get_connector(connector_name).get_available_balance(asset)

    def get_order_book(self, connector_name: str, trading_pair: str):
        return self.get_connector_with_fallback(connector_name).get_order_book(trading_pair)

    def get_price_by_type(self, connector_name: str, trading_pair: str, price_type: PriceType = PriceType.MidPrice):
        return self.get_connector_with_fallback(connector_name).get_price_by_type(trading_pair, price_type)

    def get_funding_info(self, connector_name: str, trading_pair: str):
        return self.get_connector_with_fallback(connector_name).get_funding_info(trading_pair)

    def get_candles_df(self, connector_name: str, trading_pair: str, interval: str, max_records: int = 500):
        feed = self.get_candles_feed(CandlesConfig(connector=connector_name, trading_pair=trading_pair,
                                                   interval=interval, max_records=max_records))
        return feed.candles_df.iloc[-max_records:]

    def get_trading_pairs(self, connector_name: str):
        return self.get_connector_with_fallback(connector_name).trading_pairs

    def get_trading_rules(self, connector_name: str, trading_pair: str):
        return self.get_connector_with_fallback(connector_name).trading_rules[trading_pair]

    def quantize_order_price(self, connector_name: str, trading_pair: str, price: Decimal):
        return self.get_connector_with_fallback(connector_name).quantize_order_price(trading_pair, price)

    def quantize_order_amount(self, connector_name: str, trading_pair: str, amount: Decimal):
        return self.get_connector_with_fallback(connector_name).quantize_order_amount(trading_pair, amount)

    def _book(self, connector_name: str, trading_pair: str):
        return self.get_connector_with_fallback(connector_name).get_order_book(trading_pair)

    def get_price_for_volume(self, connector_name: str, trading_pair: str, volume: float,
                             is_buy: bool) -> OrderBookQueryResult:
        return self._book(connector_name, trading_pair).get_price_for_volume(is_buy, volume)

    def get_order_book_snapshot(self, connector_name, trading_pair) -> Tuple[pd.DataFrame, pd.DataFrame]:
        return self._book(connector_name, trading_pair).snapshot

    def get_price_for_quote_volume(self, connector_name: str, trading_pair: str, quote_volume: float,
                                   is_buy: bool) -> OrderBookQueryResult:
        return self._book(connector_name, trading_pair).get_price_for_quote_volume(is_buy, quote_volume)

    def get_volume_for_price(self, connector_name: str, trading_pair: str, price: float,
                             is_buy: bool) -> OrderBookQueryResult:
        return self._book(connector_name, trading_pair).get_volume_for_price(is_buy, price)

    def get_quote_volume_for_price(self, connector_name: str, trading_pair: str, price: float,
                                   is_buy: bool) -> OrderBookQueryResult:
        return self._book(connector_name, trading_pair).get_quote_volume_for_price(is_buy, price)

    def get_vwap_for_volume(self, connector_name: str, trading_pair: str, volume: float,
                            is_buy: bool) -> OrderBookQueryResult:
        return self._book(connector_name, trading_pair).get_vwap_for_volume(is_buy, volume)

    def get_rate(self, pair: str) -> Decimal:
        return RateOracle.get_instance().get_pair_rate(pair)

    async def _safe_get_last_traded_prices(self, connector, trading_pairs, timeout=5):
        try:
            tasks = [self._safe_get_last_traded_price(connector, p) for p in trading_pairs]
            prices = await asyncio.wait_for(asyncio.gather(*tasks), timeout=timeout)
            return {pair: Decimal(rate) for pair, rate in zip(trading_pairs, prices)}
        except Exception as e:
            logging.error(f"Error getting last traded prices in connector {connector} for trading pairs "
                          f"{trading_pairs}: {e}")
            return {}

    async def _safe_get_last_traded_price(self, connector, trading_pair):
        try:
            return Decimal(await connector._get_last_traded_price(trading_pair=trading_pair))
        except Exception as e:
            logging.error(f"Error getting last traded price in connector {connector} for trading pair "
                          f"{trading_pair}: {e}")
            return Decimal(0)
