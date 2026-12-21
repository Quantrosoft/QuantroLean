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
"""XEMMExecutor: cross-exchange market making - a limit order on the maker market at the taker price plus the target
profitability; when it fills, a market order on the taker market closes the trade. The maker order is cancelled
when its profitability leaves the [min, max] band."""
import asyncio
import logging
from decimal import Decimal
from typing import Dict, Union

from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.connector.utils import split_hb_trading_pair
from hummingbot.core.data_type.common import OrderType, PriceType, TradeType
from hummingbot.core.data_type.order_candidate import OrderCandidate
from hummingbot.core.event.events import (
    BuyOrderCompletedEvent,
    BuyOrderCreatedEvent,
    MarketOrderFailureEvent,
    SellOrderCompletedEvent,
    SellOrderCreatedEvent,
)
from hummingbot.core.rate_oracle.rate_oracle import RateOracle
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.arbitrage_executor.arbitrage_executor import INTERCHANGEABLE
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.executors.xemm_executor.data_types import XEMMExecutorConfig
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder


class XEMMExecutor(ExecutorBase):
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

    def is_arbitrage_valid(self, pair1, pair2):
        base1, _ = split_hb_trading_pair(pair1)
        base2, _ = split_hb_trading_pair(pair2)
        return self._are_tokens_interchangeable(base1, base2)

    def __init__(self, strategy: ScriptStrategyBase, config: XEMMExecutorConfig, update_interval: float = 1.0,
                 max_retries: int = 10):
        if not self.is_arbitrage_valid(pair1=config.buying_market.trading_pair,
                                       pair2=config.selling_market.trading_pair):
            raise Exception("XEMM is not valid since the trading pairs are not interchangeable.")
        self.config = config
        self.rate_oracle = RateOracle.get_instance()
        buying, selling = config.buying_market, config.selling_market
        if config.maker_side == TradeType.BUY:
            maker, taker, self.maker_order_side, self.taker_order_side = buying, selling, TradeType.BUY, TradeType.SELL
        else:
            maker, taker, self.maker_order_side, self.taker_order_side = selling, buying, TradeType.SELL, TradeType.BUY
        self.maker_connector, self.maker_trading_pair = maker.connector_name, maker.trading_pair
        self.taker_connector, self.taker_trading_pair = taker.connector_name, taker.trading_pair
        _, maker_quote = split_hb_trading_pair(self.maker_trading_pair)
        _, taker_quote = split_hb_trading_pair(self.taker_trading_pair)
        self.quote_conversion_pair = f"{taker_quote}-{maker_quote}"
        taker_connector = strategy.connectors[self.taker_connector]
        if not self.is_amm_connector(exchange=self.taker_connector):
            if OrderType.MARKET not in taker_connector.supported_order_types():
                raise ValueError(f"{self.taker_connector} does not support market orders.")
        self._taker_result_price = Decimal("1")
        self._maker_target_price = Decimal("1")
        self._tx_cost = Decimal("1")
        self._tx_cost_pct = Decimal("1")
        self._current_trade_profitability = Decimal("0")
        self.maker_order = None
        self.taker_order = None
        self.failed_orders = []
        self._current_retries = 0
        self._max_retries = max_retries
        super().__init__(strategy=strategy, connectors=[buying.connector_name, selling.connector_name],
                         config=config, update_interval=update_interval)

    async def validate_sufficient_balance(self):
        mid = self.get_price(self.maker_connector, self.maker_trading_pair, price_type=PriceType.MidPrice)
        maker = OrderCandidate(trading_pair=self.maker_trading_pair, is_maker=True, order_type=OrderType.LIMIT,
                               order_side=self.maker_order_side, amount=self.config.order_amount, price=mid)
        taker = OrderCandidate(trading_pair=self.taker_trading_pair, is_maker=False, order_type=OrderType.MARKET,
                               order_side=self.taker_order_side, amount=self.config.order_amount, price=mid)
        maker_adj = self.adjust_order_candidates(self.maker_connector, [maker])[0]
        taker_adj = self.adjust_order_candidates(self.taker_connector, [taker])[0]
        if maker_adj.amount == Decimal("0") or taker_adj.amount == Decimal("0"):
            self.close_type = CloseType.INSUFFICIENT_BALANCE
            self.logger().error("Not enough budget to open position.")
            self.stop()

    async def control_task(self):
        if self.status == RunnableStatus.RUNNING:
            await self.update_prices_and_tx_costs()
            await self.control_maker_order()
        elif self.status == RunnableStatus.SHUTTING_DOWN:
            await self.control_shutdown_process()

    async def control_maker_order(self):
        if self.maker_order is None:
            await self.create_maker_order()
        else:
            await self.control_update_maker_order()

    async def update_prices_and_tx_costs(self):
        self._taker_result_price = await self.get_resulting_price_for_amount(
            connector=self.taker_connector, trading_pair=self.taker_trading_pair,
            is_buy=self.taker_order_side == TradeType.BUY, order_amount=self.config.order_amount)
        await self.update_tx_costs()
        target, cost = self.config.target_profitability, self._tx_cost_pct
        if self.taker_order_side == TradeType.BUY:
            self._maker_target_price = self._taker_result_price / (Decimal("1") - target - cost)
        else:
            self._maker_target_price = self._taker_result_price / (Decimal("1") + target + cost)

    async def update_tx_costs(self):
        base, _ = split_hb_trading_pair(trading_pair=self.config.buying_market.trading_pair)
        base_unwrapped = base[1:] if base.startswith("W") else base
        taker = asyncio.create_task(self.get_tx_cost_in_asset(
            exchange=self.taker_connector, trading_pair=self.taker_trading_pair, order_type=OrderType.MARKET,
            is_buy=self.taker_order_side == TradeType.BUY, order_amount=self.config.order_amount,
            asset=base_unwrapped))
        maker = asyncio.create_task(self.get_tx_cost_in_asset(
            exchange=self.maker_connector, trading_pair=self.maker_trading_pair, order_type=OrderType.LIMIT,
            is_buy=self.maker_order_side == TradeType.BUY, order_amount=self.config.order_amount,
            asset=base_unwrapped))
        taker_fee, maker_fee = await asyncio.gather(taker, maker)
        self._tx_cost = taker_fee + maker_fee
        self._tx_cost_pct = self._tx_cost / self.config.order_amount

    async def get_tx_cost_in_asset(self, exchange: str, trading_pair: str, is_buy: bool, order_amount: Decimal,
                                   asset: str, order_type: OrderType = OrderType.MARKET):
        connector = self.connectors[exchange]
        if self.is_amm_connector(exchange=exchange):
            gas = connector.network_transaction_fee
            rate = RateOracle.get_instance().get_pair_rate(f"{asset}-{gas.token}")
            if rate is None:
                self.logger().warning(f"Could not get conversion rate for {asset}-{gas.token}")
                return Decimal("0")
            return gas.amount / rate
        fee = connector.get_fee(base_currency=asset, quote_currency=trading_pair.split("-")[1], order_type=order_type,
                                order_side=TradeType.BUY if is_buy else TradeType.SELL, amount=order_amount,
                                price=self._taker_result_price, is_maker=order_type.is_limit_type())
        return fee.fee_amount_in_token(trading_pair=trading_pair, price=self._taker_result_price,
                                       order_amount=order_amount, token=asset, exchange=connector)

    async def get_resulting_price_for_amount(self, connector: str, trading_pair: str, is_buy: bool,
                                             order_amount: Decimal):
        return await self.connectors[connector].get_quote_price(trading_pair, is_buy, order_amount)

    async def create_maker_order(self):
        order_id = self.place_order(connector_name=self.maker_connector, trading_pair=self.maker_trading_pair,
                                    order_type=OrderType.LIMIT, side=self.maker_order_side,
                                    amount=self.config.order_amount, price=self._maker_target_price)
        self.maker_order = TrackedOrder(order_id=order_id)
        self.logger().info(f"Created maker order {order_id} at price {self._maker_target_price}.")

    async def control_shutdown_process(self):
        if self.maker_order.is_done and self.taker_order.is_done:
            self.logger().info("Both orders are done, executor terminated.")
            self.stop()

    async def control_update_maker_order(self):
        await self.update_current_trade_profitability()
        net = self._current_trade_profitability - self._tx_cost_pct
        if net < self.config.min_profitability:
            self.logger().info(f"Order {self.maker_order.order_id} profitability {net} is below minimum "
                               f"profitability {self.config.min_profitability}. Cancelling order.")
            self._strategy.cancel(self.maker_connector, self.maker_trading_pair, self.maker_order.order_id)
            self.maker_order = None
        elif net > self.config.max_profitability:
            self.logger().info(f"Order {self.maker_order.order_id} profitability {net} is above maximum "
                               f"profitability {self.config.max_profitability}. Cancelling order.")
            self._strategy.cancel(self.maker_connector, self.maker_trading_pair, self.maker_order.order_id)
            self.maker_order = None

    async def update_current_trade_profitability(self):
        profitability = Decimal("0")
        if self.maker_order and self.maker_order.order and self.maker_order.order.is_open:
            maker_price = self.maker_order.order.price
            try:
                rate = await self.get_quote_asset_conversion_rate()
                taker_price = self._taker_result_price * rate
                if self.maker_order_side == TradeType.BUY:
                    profitability = (taker_price - maker_price) / maker_price
                else:
                    profitability = (maker_price - taker_price) / maker_price
            except Exception as e:
                self.logger().error(f"Error calculating trade profitability: {e}")
                return Decimal("0")
        self._current_trade_profitability = profitability
        return profitability

    def process_order_created_event(self, event_tag: int, market: ConnectorBase,
                                    event: Union[BuyOrderCreatedEvent, SellOrderCreatedEvent]):
        if self.maker_order and event.order_id == self.maker_order.order_id:
            self.logger().info(f"Maker order {event.order_id} created.")
            self.maker_order.order = self.get_in_flight_order(self.maker_connector, event.order_id)
        elif self.taker_order and event.order_id == self.taker_order.order_id:
            self.logger().info(f"Taker order {event.order_id} created.")
            self.taker_order.order = self.get_in_flight_order(self.taker_connector, event.order_id)

    def process_order_completed_event(self, event_tag: int, market: ConnectorBase,
                                      event: Union[BuyOrderCompletedEvent, SellOrderCompletedEvent]):
        if self.maker_order and event.order_id == self.maker_order.order_id:
            self.logger().info(f"Maker order {event.order_id} completed. Executing taker order.")
            self.place_taker_order()
            self._status = RunnableStatus.SHUTTING_DOWN

    def place_taker_order(self):
        order_id = self.place_order(connector_name=self.taker_connector, trading_pair=self.taker_trading_pair,
                                    order_type=OrderType.MARKET, side=self.taker_order_side,
                                    amount=self.config.order_amount)
        self.taker_order = TrackedOrder(order_id=order_id)

    def process_order_failed_event(self, _, market, event: MarketOrderFailureEvent):
        if self.maker_order and self.maker_order.order_id == event.order_id:
            self.failed_orders.append(self.maker_order)
            self.maker_order = None
            self._current_retries += 1
        elif self.taker_order and self.taker_order.order_id == event.order_id:
            self.failed_orders.append(self.taker_order)
            self._current_retries += 1
            self.place_taker_order()

    def get_custom_info(self) -> Dict:
        return {
            "side": self.config.maker_side,
            "maker_connector": self.maker_connector,
            "maker_trading_pair": self.maker_trading_pair,
            "taker_connector": self.taker_connector,
            "taker_trading_pair": self.taker_trading_pair,
            "min_profitability": self.config.min_profitability,
            "target_profitability_pct": self.config.target_profitability,
            "max_profitability": self.config.max_profitability,
            "trade_profitability": self._current_trade_profitability,
            "tx_cost": self._tx_cost,
            "tx_cost_pct": self._tx_cost_pct,
            "taker_price": self._taker_result_price,
            "maker_target_price": self._maker_target_price,
            "net_profitability": self._current_trade_profitability - self._tx_cost_pct,
            "order_amount": self.config.order_amount,
        }

    def early_stop(self, keep_position: bool = False):
        if self.maker_order and self.maker_order.order and self.maker_order.order.is_open:
            self.logger().info(f"Cancelling maker order {self.maker_order.order_id}.")
            self._strategy.cancel(self.maker_connector, self.maker_trading_pair, self.maker_order.order_id)
        self.close_type = CloseType.EARLY_STOP
        self.stop()

    def get_cum_fees_quote(self) -> Decimal:
        if self.is_closed and self.maker_order and self.taker_order:
            return self.maker_order.cum_fees_quote + self.taker_order.cum_fees_quote
        return Decimal("0")

    def get_net_pnl_quote(self) -> Decimal:
        if (self.is_closed and self.maker_order and self.taker_order
                and self.maker_order.is_done and self.taker_order.is_done):
            maker = self.maker_order.executed_amount_base * self.maker_order.average_executed_price
            taker = self.taker_order.executed_amount_base * self.taker_order.average_executed_price
            return taker - maker - self.get_cum_fees_quote()
        return Decimal("0")

    def get_net_pnl_pct(self) -> Decimal:
        return self.get_net_pnl_quote() / self.config.order_amount

    async def get_quote_asset_conversion_rate(self) -> Decimal:
        try:
            rate = self.rate_oracle.get_pair_rate(self.quote_conversion_pair)
            if rate is None:
                self.logger().error(f"Could not fetch conversion rate for {self.quote_conversion_pair}")
                raise ValueError(f"Could not fetch conversion rate for {self.quote_conversion_pair}")
            return rate
        except Exception as e:
            self.logger().error(f"Error fetching conversion rate for {self.quote_conversion_pair}: {e}")
            raise

    def to_format_status(self):
        net = (self._current_trade_profitability - self._tx_cost_pct) * 100
        return f"""
Maker Side: {self.maker_order_side}
-----------------------------------------------------------------------------------------------------------------------
    - Maker: {self.maker_connector} {self.maker_trading_pair} | Taker: {self.taker_connector} {self.taker_trading_pair}
    - Min profitability: {self.config.min_profitability * 100:.2f}% | Target profitability: {self.config.target_profitability * 100:.2f}% | Max profitability: {self.config.max_profitability * 100:.2f}% | Current profitability: {net:.2f}%
    - Trade profitability: {self._current_trade_profitability * 100:.2f}% | Tx cost: {self._tx_cost_pct * 100:.2f}%
    - Taker result price: {self._taker_result_price:.3f} | Tx cost: {self._tx_cost:.3f} {self.maker_trading_pair.split('-')[-1]} | Order amount (Base): {self.config.order_amount:.2f}
-----------------------------------------------------------------------------------------------------------------------
"""
