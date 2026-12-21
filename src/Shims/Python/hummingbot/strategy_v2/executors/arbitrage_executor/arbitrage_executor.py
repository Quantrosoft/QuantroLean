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
"""ArbitrageExecutor: buys on one market and sells the interchangeable asset on another with market orders once
the price difference after transaction costs is above min_profitability."""
import asyncio
import logging
from decimal import Decimal
from typing import Dict, Union

from hummingbot.connector.utils import split_hb_trading_pair
from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.core.event.events import BuyOrderCreatedEvent, MarketOrderFailureEvent, SellOrderCreatedEvent
from hummingbot.core.rate_oracle.rate_oracle import RateOracle
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.arbitrage_executor.data_types import ArbitrageExecutorConfig
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder

INTERCHANGEABLE = [{"WETH", "ETH"}, {"WBTC", "BTC"}, {"WBNB", "BNB"}, {"WPOL", "POL"}, {"WAVAX", "AVAX"},
                   {"WONE", "ONE"}, {"USDC", "USDC.E"}, {"WBTC", "BTC"}, {"USOL", "SOL"}, {"UETH", "ETH"},
                   {"UBTC", "BTC"}]


class ArbitrageExecutor(ExecutorBase):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    @staticmethod
    def _are_tokens_interchangeable(first_token: str, second_token: str):
        same = first_token == second_token
        listed = any({first_token, second_token} <= pair for pair in INTERCHANGEABLE)
        stable = "USD" in first_token and "USD" in second_token
        return same or listed or stable

    def __init__(self, strategy: ScriptStrategyBase, config: ArbitrageExecutorConfig, update_interval: float = 1.0,
                 max_retries: int = 3):
        if not self.is_arbitrage_valid(pair1=config.buying_market.trading_pair,
                                       pair2=config.selling_market.trading_pair):
            raise Exception("Arbitrage is not valid since the trading pairs are not interchangeable.")
        super().__init__(strategy=strategy,
                         connectors=[config.buying_market.connector_name, config.selling_market.connector_name],
                         config=config, update_interval=update_interval)
        self.config = config
        self.buying_market = config.buying_market
        self.selling_market = config.selling_market
        self.min_profitability = config.min_profitability
        self.order_amount = config.order_amount
        self.max_retries = max_retries
        self._buy_order: TrackedOrder = TrackedOrder()
        self._sell_order: TrackedOrder = TrackedOrder()
        self._last_buy_price = Decimal("1")
        self._last_sell_price = Decimal("1")
        self._trade_pnl_pct = Decimal("0")
        self._last_tx_cost = Decimal("0")
        self._last_buy_fee = Decimal("0")
        self._last_sell_fee = Decimal("0")
        self._current_profitability = Decimal("0")
        self._amm_gas_amount = Decimal("0")
        self._amm_gas_cost = Decimal("0")
        _, buy_quote = split_hb_trading_pair(self.buying_market.trading_pair)
        _, sell_quote = split_hb_trading_pair(self.selling_market.trading_pair)
        self.quote_conversion_pair = f"{sell_quote}-{buy_quote}"
        self.rate_oracle = RateOracle.get_instance()
        self._cumulative_failures = 0

    def _insufficient(self, connector_name: str, asset: str, actual, needed, verb: str):
        self.logger().info(f"Insufficient balance in exchange {connector_name} to {verb} {asset} "
                           f"Actual: {actual} --> Needed: {needed}")
        self.close_type = CloseType.INSUFFICIENT_BALANCE
        self.logger().error("Not enough budget to open position.")
        self.stop()

    async def validate_sufficient_balance(self):
        sell_base = self.selling_market.trading_pair.split("-")[0]
        base_available = self.connectors[self.selling_market.connector_name].get_available_balance(sell_base)
        if self.order_amount > base_available:
            self._insufficient(self.selling_market.connector_name, sell_base, base_available, self.order_amount,
                               "sell")
            return
        price = await self.get_resulting_price_for_amount(exchange=self.buying_market.connector_name,
                                                          trading_pair=self.buying_market.trading_pair,
                                                          is_buy=True, order_amount=self.order_amount)
        buy_quote = self.buying_market.trading_pair.split("-")[1]
        quote_available = self.connectors[self.buying_market.connector_name].get_available_balance(buy_quote)
        if self.order_amount * price > quote_available:
            self._insufficient(self.buying_market.connector_name, buy_quote, quote_available,
                               self.order_amount * price, "buy")
            return

    def is_arbitrage_valid(self, pair1, pair2):
        base1, _ = split_hb_trading_pair(pair1)
        base2, _ = split_hb_trading_pair(pair2)
        return self._are_tokens_interchangeable(base1, base2)

    def get_net_pnl_quote(self) -> Decimal:
        if self.close_type == CloseType.COMPLETED:
            sell_quote = self.sell_order.order.executed_amount_base * self.sell_order.average_executed_price
            buy_quote = self.buy_order.order.executed_amount_base * self.buy_order.average_executed_price
            return sell_quote - buy_quote - self.cum_fees_quote
        return Decimal("0")

    def get_net_pnl_pct(self) -> Decimal:
        if self.is_closed and self.buy_order.order and self.buy_order.order.executed_amount_base > 0:
            return self.net_pnl_quote / self.buy_order.order.executed_amount_base
        return Decimal("0")

    def get_cum_fees_quote(self) -> Decimal:
        return self.buy_order.cum_fees_quote + self.sell_order.cum_fees_quote

    @property
    def buy_order(self) -> TrackedOrder:
        return self._buy_order

    @buy_order.setter
    def buy_order(self, value: TrackedOrder):
        self._buy_order = value

    @property
    def sell_order(self) -> TrackedOrder:
        return self._sell_order

    @sell_order.setter
    def sell_order(self, value: TrackedOrder):
        self._sell_order = value

    async def get_resulting_price_for_amount(self, exchange: str, trading_pair: str, is_buy: bool,
                                             order_amount: Decimal):
        return await self.connectors[exchange].get_quote_price(trading_pair, is_buy, order_amount)

    async def control_task(self):
        if self.status == RunnableStatus.RUNNING:
            try:
                await self.update_trade_pnl_pct()
                await self.update_tx_cost()
                self._current_profitability = ((self._trade_pnl_pct * self.order_amount - self._last_tx_cost)
                                               / self.order_amount)
                if self._current_profitability > self.min_profitability:
                    await self.execute_arbitrage()
            except Exception as e:
                self.logger().error(f"Error calculating profitability: {e}")
        elif self.status == RunnableStatus.SHUTTING_DOWN:
            if self._cumulative_failures > self.max_retries:
                self.close_type = CloseType.FAILED
                self.stop()
            else:
                self.check_order_status()

    def early_stop(self, keep_position: bool = False):
        self.close_type = CloseType.EARLY_STOP
        self.stop()

    def check_order_status(self):
        if (self.buy_order.order and self.buy_order.order.is_filled
                and self.sell_order.order and self.sell_order.order.is_filled):
            self.close_type = CloseType.COMPLETED
            self.stop()

    async def execute_arbitrage(self):
        self._status = RunnableStatus.SHUTTING_DOWN
        self.place_buy_arbitrage_order()
        self.place_sell_arbitrage_order()

    def place_buy_arbitrage_order(self):
        self.buy_order.order_id = self.place_order(connector_name=self.buying_market.connector_name,
                                                   trading_pair=self.buying_market.trading_pair,
                                                   order_type=OrderType.MARKET, side=TradeType.BUY,
                                                   amount=self.order_amount, price=self._last_buy_price)

    def place_sell_arbitrage_order(self):
        self.sell_order.order_id = self.place_order(connector_name=self.selling_market.connector_name,
                                                    trading_pair=self.selling_market.trading_pair,
                                                    order_type=OrderType.MARKET, side=TradeType.SELL,
                                                    amount=self.order_amount, price=self._last_sell_price)

    async def update_tx_cost(self):
        base, _ = split_hb_trading_pair(trading_pair=self.buying_market.trading_pair)
        base_unwrapped = base[1:] if base.startswith("W") else base
        self._last_buy_fee = await self.get_tx_cost_in_asset(exchange=self.buying_market.connector_name,
                                                             trading_pair=self.buying_market.trading_pair,
                                                             is_buy=True, order_amount=self.order_amount,
                                                             asset=base_unwrapped)
        self._last_sell_fee = await self.get_tx_cost_in_asset(exchange=self.selling_market.connector_name,
                                                              trading_pair=self.selling_market.trading_pair,
                                                              is_buy=False, order_amount=self.order_amount,
                                                              asset=base_unwrapped)
        self._last_tx_cost = self._last_buy_fee + self._last_sell_fee

    async def get_buy_and_sell_prices(self):
        buy = asyncio.create_task(self.get_resulting_price_for_amount(
            exchange=self.buying_market.connector_name, trading_pair=self.buying_market.trading_pair,
            is_buy=True, order_amount=self.order_amount))
        sell = asyncio.create_task(self.get_resulting_price_for_amount(
            exchange=self.selling_market.connector_name, trading_pair=self.selling_market.trading_pair,
            is_buy=False, order_amount=self.order_amount))
        return await asyncio.gather(buy, sell)

    async def update_trade_pnl_pct(self):
        self._last_buy_price, self._last_sell_price = await self.get_buy_and_sell_prices()
        if not self._last_buy_price or not self._last_sell_price:
            raise Exception("Could not get buy and sell prices")
        rate = await self.get_quote_asset_conversion_rate()
        self._trade_pnl_pct = (self._last_sell_price * rate - self._last_buy_price) / self._last_buy_price

    async def get_quote_asset_conversion_rate(self) -> Decimal:
        try:
            return self.rate_oracle.get_pair_rate(self.quote_conversion_pair)
        except Exception as e:
            self.logger().error(f"Error fetching conversion rate for {self.quote_conversion_pair}: {e}")
            raise

    async def get_tx_cost_in_asset(self, exchange: str, trading_pair: str, is_buy: bool, order_amount: Decimal,
                                   asset: str):
        connector = self.connectors[exchange]
        price = await self.get_resulting_price_for_amount(exchange, trading_pair, is_buy, order_amount)
        if self.is_amm_connector(exchange=exchange):
            return connector.network_transaction_fee.amount / self.config.gas_conversion_price
        fee = connector.get_fee(base_currency=asset, quote_currency=asset, order_type=OrderType.MARKET,
                                order_side=TradeType.BUY if is_buy else TradeType.SELL, amount=order_amount,
                                price=price, is_maker=False)
        return fee.fee_amount_in_token(trading_pair=trading_pair, price=price, order_amount=order_amount,
                                       token=asset, exchange=connector)

    def process_order_created_event(self, _, market, event: Union[BuyOrderCreatedEvent, SellOrderCreatedEvent]):
        if self.buy_order.order_id == event.order_id:
            self.buy_order.order = self.get_in_flight_order(self.buying_market.connector_name, event.order_id)
            self.logger().info("Buy Order Created")
        elif self.sell_order.order_id == event.order_id:
            self.logger().info("Sell Order Created")
            self.sell_order.order = self.get_in_flight_order(self.selling_market.connector_name, event.order_id)

    def process_order_failed_event(self, _, market, event: MarketOrderFailureEvent):
        if self.buy_order.order_id == event.order_id:
            self.place_buy_arbitrage_order()
            self._cumulative_failures += 1
        elif self.sell_order.order_id == event.order_id:
            self.place_sell_arbitrage_order()
            self._cumulative_failures += 1

    def get_custom_info(self) -> Dict:
        return {
            "buy_connector": self.buying_market.connector_name,
            "sell_connector": self.selling_market.connector_name,
            "buy_pair": self.buying_market.trading_pair,
            "sell_pair": self.selling_market.trading_pair,
            "buy_price": self._last_buy_price,
            "sell_price": self._last_sell_price,
            "trade_pnl_pct": self._trade_pnl_pct,
            "tx_cost_pct": self._last_tx_cost / self.order_amount,
            "profit_pct": self._current_profitability,
            "failures": self._cumulative_failures,
        }

    def to_format_status(self):
        lines = []
        if self._last_buy_price and self._last_sell_price:
            trade_pnl_pct = (self._last_sell_price - self._last_buy_price) / self._last_buy_price
            tx_cost_pct = self._last_tx_cost / self.order_amount
            _, quote = split_hb_trading_pair(trading_pair=self.buying_market.trading_pair)
            lines.extend([f"""
    Arbitrage Status: {self.status} | Close Type: {self.close_type}
    - BUY: {self.buying_market.connector_name}:{self.buying_market.trading_pair}  --> SELL: {self.selling_market.connector_name}:{self.selling_market.trading_pair} | Amount: {self.order_amount:.2f}
    - Trade PnL (%): {trade_pnl_pct * 100:.2f} % | TX Cost (%): -{tx_cost_pct * 100:.2f} % | Net PnL (%): {(trade_pnl_pct - tx_cost_pct) * 100:.2f} %
    -------------------------------------------------------------------------------
    """])
            if self.close_type == CloseType.COMPLETED:
                lines.extend([f"Total Profit (%): {self.net_pnl_pct * 100:.2f} | "
                              f"Total Profit ({quote}): {self.net_pnl_quote:.4f}"])
            return lines
        msg = ["There was an error while formatting the status for the executor."]
        self.logger().warning(msg)
        return lines.extend(msg)
