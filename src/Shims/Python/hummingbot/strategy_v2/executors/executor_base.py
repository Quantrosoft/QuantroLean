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
"""ExecutorBase: an executor runs one trading task (a position, a DCA, a grid ...) in its own control loop. It
places orders through the strategy and listens to the order events of its connectors while it runs."""
import asyncio
from decimal import Decimal
from functools import lru_cache
from typing import Dict, List, Optional, Tuple, Union

from hummingbot.client.settings import AllConnectorSettings
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.connector.trading_rule import TradingRule
from hummingbot.core.data_type.common import OrderType, PositionAction, PriceType, TradeType
from hummingbot.core.data_type.order_candidate import OrderCandidate
from hummingbot.core.event.event_forwarder import SourceInfoEventForwarder
from hummingbot.core.event.events import (
    BuyOrderCompletedEvent,
    BuyOrderCreatedEvent,
    MarketEvent,
    MarketOrderFailureEvent,
    OrderCancelledEvent,
    OrderFilledEvent,
    SellOrderCompletedEvent,
    SellOrderCreatedEvent,
)
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.data_types import ExecutorConfigBase
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType
from hummingbot.strategy_v2.models.executors_info import ExecutorInfo
from hummingbot.strategy_v2.runnable_base import RunnableBase


class ExecutorBase(RunnableBase):
    def __init__(self, strategy: ScriptStrategyBase, connectors: List[str], config: ExecutorConfigBase,
                 update_interval: float = 0.5):
        super().__init__(update_interval)
        self.config = config
        self.close_type: Optional[CloseType] = None
        self.close_timestamp: Optional[float] = None
        self._strategy: ScriptStrategyBase = strategy
        self._held_position_orders = []
        self.connectors = {name: c for name, c in strategy.connectors.items() if name in connectors}
        self._create_buy_order_forwarder = SourceInfoEventForwarder(self.process_order_created_event)
        self._create_sell_order_forwarder = SourceInfoEventForwarder(self.process_order_created_event)
        self._fill_order_forwarder = SourceInfoEventForwarder(self.process_order_filled_event)
        self._complete_buy_order_forwarder = SourceInfoEventForwarder(self.process_order_completed_event)
        self._complete_sell_order_forwarder = SourceInfoEventForwarder(self.process_order_completed_event)
        self._cancel_order_forwarder = SourceInfoEventForwarder(self.process_order_canceled_event)
        self._failed_order_forwarder = SourceInfoEventForwarder(self.process_order_failed_event)
        self._event_pairs: List[Tuple[MarketEvent, SourceInfoEventForwarder]] = [
            (MarketEvent.OrderCancelled, self._cancel_order_forwarder),
            (MarketEvent.BuyOrderCreated, self._create_buy_order_forwarder),
            (MarketEvent.SellOrderCreated, self._create_sell_order_forwarder),
            (MarketEvent.OrderFilled, self._fill_order_forwarder),
            (MarketEvent.BuyOrderCompleted, self._complete_buy_order_forwarder),
            (MarketEvent.SellOrderCompleted, self._complete_sell_order_forwarder),
            (MarketEvent.OrderFailure, self._failed_order_forwarder),
        ]
        try:   # [OLD-START] until 2024 an executor started when it was made; one nobody has started by then starts itself
            asyncio.get_running_loop().call_soon(self.start)
        except RuntimeError:   # made outside of the event loop
            pass

    @property
    def status(self):
        return self._status

    @property
    def is_trading(self):
        return self.is_active and self.net_pnl_quote != 0

    @property
    def filled_amount_quote(self):
        return Decimal("0")

    @property
    def is_active(self):
        return self._status in [RunnableStatus.RUNNING, RunnableStatus.NOT_STARTED]

    @property
    def is_closed(self):
        return self._status == RunnableStatus.TERMINATED

    @property
    def executor_info(self) -> ExecutorInfo:
        ei = ExecutorInfo(id=self.config.id, timestamp=self.config.timestamp, type=self.config.type,
                          status=self.status, close_type=self.close_type, close_timestamp=self.close_timestamp,
                          config=self.config, net_pnl_pct=self.net_pnl_pct, net_pnl_quote=self.net_pnl_quote,
                          cum_fees_quote=self.cum_fees_quote, filled_amount_quote=self.filled_amount_quote,
                          is_active=self.is_active, is_trading=self.is_trading,
                          custom_info=self.get_custom_info(), controller_id=self.config.controller_id)
        zero = Decimal("0")
        ei.filled_amount_quote = ei.filled_amount_quote if not ei.filled_amount_quote.is_nan() else zero
        ei.net_pnl_quote = ei.net_pnl_quote if not ei.net_pnl_quote.is_nan() else zero
        ei.cum_fees_quote = ei.cum_fees_quote if not ei.cum_fees_quote.is_nan() else zero
        ei.net_pnl_pct = ei.net_pnl_pct if not ei.net_pnl_pct.is_nan() else zero
        return ei

    def get_custom_info(self) -> Dict:
        return {}

    @staticmethod
    def is_perpetual_connector(connector_name: str):
        return "perpetual" in connector_name.lower()

    @staticmethod
    @lru_cache(maxsize=10)
    def is_amm_connector(exchange: str) -> bool:
        return exchange in sorted(AllConnectorSettings.get_gateway_amm_connector_names())

    def start(self):
        if self._status == RunnableStatus.NOT_STARTED:
            super().start()
            self.register_events()

    def stop(self):
        self.close_timestamp = self._strategy.current_timestamp
        super().stop()
        self.unregister_events()

    async def on_start(self):
        await self.validate_sufficient_balance()

    def on_stop(self):
        pass

    def early_stop(self, keep_position: bool = False):
        raise NotImplementedError

    async def validate_sufficient_balance(self):
        raise NotImplementedError

    @property
    def net_pnl_quote(self) -> Decimal:
        return self.get_net_pnl_quote()

    @property
    def net_pnl_pct(self) -> Decimal:
        return self.get_net_pnl_pct()

    @property
    def cum_fees_quote(self) -> Decimal:
        return self.get_cum_fees_quote()

    def get_net_pnl_quote(self) -> Decimal:
        raise NotImplementedError

    def get_net_pnl_pct(self) -> Decimal:
        raise NotImplementedError

    def get_cum_fees_quote(self) -> Decimal:
        raise NotImplementedError

    def get_in_flight_order(self, connector_name: str, order_id: str):
        return self.connectors[connector_name]._order_tracker.fetch_order(client_order_id=order_id)

    def register_events(self):
        for connector in self.connectors.values():
            for tag, forwarder in self._event_pairs:
                connector.add_listener(tag, forwarder)

    def unregister_events(self):
        for connector in self.connectors.values():
            for tag, forwarder in self._event_pairs:
                connector.remove_listener(tag, forwarder)

    def adjust_order_candidates(self, exchange: str, order_candidates: List[OrderCandidate]) -> List[OrderCandidate]:
        return self.connectors[exchange].budget_checker.adjust_candidates(order_candidates)

    def place_order(self, connector_name: str, trading_pair: str, order_type: OrderType, side: TradeType,
                    amount: Decimal, position_action: PositionAction = PositionAction.NIL, price=Decimal("NaN")):
        if order_type == OrderType.LIMIT_MAKER:   # the paper exchange knows market and limit orders
            order_type = OrderType.LIMIT
        if side == TradeType.BUY:
            return self._strategy.buy(connector_name, trading_pair, amount, order_type, price, position_action)
        return self._strategy.sell(connector_name, trading_pair, amount, order_type, price, position_action)

    def get_price(self, connector_name: str, trading_pair: str, price_type: PriceType = PriceType.MidPrice):
        return self.connectors[connector_name].get_price_by_type(trading_pair, price_type)

    def get_trading_rules(self, connector_name: str, trading_pair: str) -> TradingRule:
        return self.connectors[connector_name].trading_rules[trading_pair]

    def get_order_book(self, connector_name: str, trading_pair: str):
        return self.connectors[connector_name].get_order_book(connector_name, trading_pair)

    def get_balance(self, connector_name: str, asset: str):
        return self.connectors[connector_name].get_balance(asset)

    def get_available_balance(self, connector_name: str, asset: str):
        return self.connectors[connector_name].get_available_balance(asset)

    def get_active_orders(self, connector_name: str):
        return self._strategy.get_active_orders(connector_name)

    def process_order_completed_event(self, event_tag: int, market: ConnectorBase,
                                      event: Union[BuyOrderCompletedEvent, SellOrderCompletedEvent]):
        pass

    def process_order_created_event(self, event_tag: int, market: ConnectorBase,
                                    event: Union[BuyOrderCreatedEvent, SellOrderCreatedEvent]):
        pass

    def process_order_canceled_event(self, event_tag: int, market: ConnectorBase, event: OrderCancelledEvent):
        pass

    def process_order_filled_event(self, event_tag: int, market: ConnectorBase, event: OrderFilledEvent):
        pass

    def process_order_failed_event(self, event_tag: int, market: ConnectorBase, event: MarketOrderFailureEvent):
        pass
