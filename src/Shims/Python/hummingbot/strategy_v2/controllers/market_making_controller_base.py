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
"""Market-making controller: one executor per spread level and side around the reference price, refreshed after
executor_refresh_time; on spot a market order rebalances the base position to what the sell levels need."""
from decimal import Decimal
from typing import List, Optional, Tuple, Union

from pydantic import Field, field_validator
from pydantic_core.core_schema import ValidationInfo

from hummingbot.core.data_type.common import MarketDict, OrderType, PositionMode, PriceType, TradeType
from hummingbot.strategy_v2.controllers.controller_base import ControllerBase, ControllerConfigBase
from hummingbot.strategy_v2.controllers.directional_trading_controller_base import (
    _prompt,
    parse_decimal_text,
    parse_order_type,
    parse_position_mode,
    parse_trailing_stop_text,
)
from hummingbot.strategy_v2.executors.data_types import ConnectorPair
from hummingbot.strategy_v2.executors.order_executor.data_types import ExecutionStrategy, OrderExecutorConfig
from hummingbot.strategy_v2.executors.position_executor.data_types import TrailingStop, TripleBarrierConfig
from hummingbot.strategy_v2.models.executor_actions import CreateExecutorAction, ExecutorAction, StopExecutorAction
from hummingbot.strategy_v2.models.executors import CloseType


class MarketMakingControllerConfigBase(ControllerConfigBase):
    controller_type: str = "market_making"
    connector_name: str = Field(default="binance_perpetual", json_schema_extra=_prompt(
        "Enter the connector name (e.g., binance_perpetual): "))
    trading_pair: str = Field(default="WLD-USDT", json_schema_extra=_prompt(
        "Enter the trading pair to trade on (e.g., WLD-USDT): "))
    buy_spreads: List[float] = Field(default="0.01,0.02", json_schema_extra=_prompt(
        "Enter a comma-separated list of buy spreads (e.g., '0.01, 0.02'): ", True))
    sell_spreads: List[float] = Field(default="0.01,0.02", json_schema_extra=_prompt(
        "Enter a comma-separated list of sell spreads (e.g., '0.01, 0.02'): ", True))
    buy_amounts_pct: Union[List[Decimal], None] = Field(default=None, json_schema_extra=_prompt(
        "Enter a comma-separated list of buy amounts as percentages (e.g., '50, 50'), or leave blank to distribute "
        "equally: ", True))
    sell_amounts_pct: Union[List[Decimal], None] = Field(default=None, json_schema_extra=_prompt(
        "Enter a comma-separated list of sell amounts as percentages (e.g., '50, 50'), or leave blank to distribute "
        "equally: ", True))
    executor_refresh_time: int = Field(default=60 * 5, json_schema_extra=_prompt(
        "Enter the refresh time in seconds for executors (e.g., 300 for 5 minutes): ", True))
    cooldown_time: int = Field(default=15, json_schema_extra=_prompt(
        "Enter the cooldown time in seconds between replacing an executor that traded (e.g., 15): ", True))
    leverage: int = Field(default=20, json_schema_extra=_prompt(
        "Enter the leverage to use for trading (e.g., 20 for 20x leverage). Set it to 1 for spot trading: "))
    position_mode: PositionMode = Field(default="HEDGE", json_schema_extra=_prompt(
        "Enter the position mode (HEDGE/ONEWAY): ", on_new=False))
    stop_loss: Optional[Decimal] = Field(default=Decimal("0.03"), gt=0, json_schema_extra=_prompt(
        "Enter the stop loss (as a decimal, e.g., 0.03 for 3%): ", True))
    take_profit: Optional[Decimal] = Field(default=Decimal("0.02"), gt=0, json_schema_extra=_prompt(
        "Enter the take profit (as a decimal, e.g., 0.02 for 2%): ", True))
    time_limit: Optional[int] = Field(default=60 * 45, gt=0, json_schema_extra=_prompt(
        "Enter the time limit in seconds (e.g., 2700 for 45 minutes): ", True))
    take_profit_order_type: OrderType = Field(default=OrderType.LIMIT, json_schema_extra=_prompt(
        "Enter the order type for take profit (LIMIT/MARKET): ", True))
    trailing_stop: Optional[TrailingStop] = Field(default=None, json_schema_extra=_prompt(
        "Enter the trailing stop as activation_price,trailing_delta (e.g., 0.015,0.003): ", True))
    position_rebalance_threshold_pct: Decimal = Field(default=Decimal("0.05"), json_schema_extra=_prompt(
        "Enter the position rebalance threshold percentage (e.g., 0.05 for 5%): ", True))
    skip_rebalance: bool = Field(default=False)

    @field_validator("trailing_stop", mode="before")
    @classmethod
    def parse_trailing_stop(cls, v):
        return parse_trailing_stop_text(v)

    @field_validator("time_limit", "stop_loss", "take_profit", "position_rebalance_threshold_pct", mode="before")
    @classmethod
    def validate_target(cls, v):
        return parse_decimal_text(v)

    @field_validator("take_profit_order_type", mode="before")
    @classmethod
    def validate_order_type(cls, v) -> OrderType:
        return parse_order_type(v)

    @field_validator("position_mode", mode="before")
    @classmethod
    def validate_position_mode(cls, v: str) -> PositionMode:
        return parse_position_mode(v)

    @field_validator("buy_spreads", "sell_spreads", mode="before")
    @classmethod
    def parse_spreads(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            if v == "":
                return []
            return [float(x.strip()) for x in v.split(",")]
        return v

    @field_validator("buy_amounts_pct", "sell_amounts_pct", mode="before")
    @classmethod
    def parse_and_validate_amounts(cls, v, validation_info: ValidationInfo):
        name = validation_info.field_name
        spreads_name = name.replace("amounts_pct", "spreads")
        if v is None or v == "":
            return [1 for _ in validation_info.data[spreads_name]]
        if isinstance(v, str):
            return [float(x.strip()) for x in v.split(",")]
        if isinstance(v, list) and len(v) != len(validation_info.data[spreads_name]):
            raise ValueError(f"The number of {name} must match the number of {spreads_name}.")
        return v

    @property
    def triple_barrier_config(self) -> TripleBarrierConfig:
        # a maker controller: opens with limit orders, stop loss and time limit go to market
        return TripleBarrierConfig(stop_loss=self.stop_loss, take_profit=self.take_profit,
                                   time_limit=self.time_limit, trailing_stop=self.trailing_stop,
                                   open_order_type=OrderType.LIMIT,
                                   take_profit_order_type=self.take_profit_order_type,
                                   stop_loss_order_type=OrderType.MARKET, time_limit_order_type=OrderType.MARKET)

    def get_spreads_and_amounts_in_quote(self, trade_type: TradeType) -> Tuple[List[float], List[float]]:
        buy_pct = getattr(self, "buy_amounts_pct")
        sell_pct = getattr(self, "sell_amounts_pct")
        total = sum(buy_pct) + sum(sell_pct)
        side_pct = buy_pct if trade_type == TradeType.BUY else sell_pct
        normalized = [pct / total for pct in side_pct]
        spreads = getattr(self, f"{trade_type.name.lower()}_spreads")
        return spreads, [pct * self.total_amount_quote for pct in normalized]

    def get_required_base_amount(self, reference_price: Decimal) -> Decimal:
        _, sell_quote = self.get_spreads_and_amounts_in_quote(TradeType.SELL)
        return sum(sell_quote) / reference_price

    def update_markets(self, markets: MarketDict) -> MarketDict:
        return markets.add_or_update(self.connector_name, self.trading_pair)


class MarketMakingControllerBase(ControllerBase):
    def __init__(self, config: MarketMakingControllerConfigBase, *args, **kwargs):
        super().__init__(config, *args, **kwargs)
        self.config = config
        self.market_data_provider.initialize_rate_sources([ConnectorPair(
            connector_name=config.connector_name, trading_pair=config.trading_pair)])

    def determine_executor_actions(self) -> List[ExecutorAction]:
        actions = []
        actions.extend(self.create_actions_proposal())
        actions.extend(self.stop_actions_proposal())
        return actions

    def create_actions_proposal(self) -> List[ExecutorAction]:
        actions = []
        rebalance = self.check_position_rebalance()
        if rebalance:
            actions.append(rebalance)
        for level_id in self.get_levels_to_execute():
            price, amount = self.get_price_and_amount(level_id)
            executor_config = self.get_executor_config(level_id, price, amount)
            if executor_config is not None:
                actions.append(CreateExecutorAction(controller_id=self.config.id, executor_config=executor_config))
        return actions

    def get_levels_to_execute(self) -> List[str]:
        working = self.filter_executors(
            executors=self.executors_info,
            filter_func=lambda x: x.is_active or (x.close_type == CloseType.STOP_LOSS and self.market_data_provider.time()
                                                  - x.close_timestamp < self.config.cooldown_time))
        return self.get_not_active_levels_ids([e.custom_info["level_id"] for e in working])

    def stop_actions_proposal(self) -> List[ExecutorAction]:
        actions = []
        actions.extend(self.executors_to_refresh())
        actions.extend(self.executors_to_early_stop())
        return actions

    def executors_to_refresh(self) -> List[ExecutorAction]:
        stale = self.filter_executors(
            executors=self.executors_info,
            filter_func=lambda x: not x.is_trading and x.is_active
            and self.market_data_provider.time() - x.timestamp > self.config.executor_refresh_time)
        return [StopExecutorAction(controller_id=self.config.id, executor_id=e.id) for e in stale]

    def executors_to_early_stop(self) -> List[ExecutorAction]:
        return []

    async def update_processed_data(self):
        price = self.market_data_provider.get_price_by_type(self.config.connector_name, self.config.trading_pair,
                                                            PriceType.MidPrice)
        self.processed_data = {"reference_price": Decimal(price), "spread_multiplier": Decimal("1")}

    def get_executor_config(self, level_id: str, price: Decimal, amount: Decimal):
        raise NotImplementedError

    def get_price_and_amount(self, level_id: str) -> Tuple[Decimal, Decimal]:
        level = self.get_level_from_level_id(level_id)
        side = self.get_trade_type_from_level_id(level_id)
        spreads, amounts_quote = self.config.get_spreads_and_amounts_in_quote(side)
        reference = Decimal(self.processed_data["reference_price"])
        spread = Decimal(spreads[int(level)]) * Decimal(self.processed_data["spread_multiplier"])
        sign = Decimal("-1") if side == TradeType.BUY else Decimal("1")
        price = reference * (1 + sign * spread)
        return price, Decimal(amounts_quote[int(level)]) / price

    def get_level_id_from_side(self, trade_type: TradeType, level: int) -> str:
        return f"{trade_type.name.lower()}_{level}"

    def get_trade_type_from_level_id(self, level_id: str) -> TradeType:
        return TradeType.BUY if level_id.startswith("buy") else TradeType.SELL

    def get_level_from_level_id(self, level_id: str) -> int:
        return int(level_id.split("_")[1])

    def get_not_active_levels_ids(self, active_levels_ids: List[str]) -> List[str]:
        missing = []
        for side, spreads in ((TradeType.BUY, self.config.buy_spreads), (TradeType.SELL, self.config.sell_spreads)):
            for level in range(len(spreads)):
                level_id = self.get_level_id_from_side(side, level)
                if level_id not in active_levels_ids:
                    missing.append(level_id)
        return missing

    def check_position_rebalance(self) -> Optional[CreateExecutorAction]:
        if ("_perpetual" in self.config.connector_name or "reference_price" not in self.processed_data
                or self.config.skip_rebalance):
            return None
        active = self.filter_executors(
            executors=self.executors_info,
            filter_func=lambda x: x.is_active and x.custom_info.get("level_id") == "position_rebalance")
        if len(active) > 0:
            return None
        required = self.config.get_required_base_amount(Decimal(self.processed_data["reference_price"]))
        diff = required - self.get_current_base_position()
        if abs(diff) > required * self.config.position_rebalance_threshold_pct:
            return self.create_position_rebalance_order(TradeType.BUY if diff > 0 else TradeType.SELL, abs(diff))
        return None

    def get_current_base_position(self) -> Decimal:
        total = Decimal("0")
        for position in self.positions_held:
            if position.connector_name == self.config.connector_name and \
                    position.trading_pair == self.config.trading_pair:
                total += position.amount if position.side == TradeType.BUY else -position.amount
        return total

    def create_position_rebalance_order(self, side: TradeType, amount: Decimal) -> CreateExecutorAction:
        config = OrderExecutorConfig(timestamp=self.market_data_provider.time(),
                                     connector_name=self.config.connector_name,
                                     trading_pair=self.config.trading_pair, execution_strategy=ExecutionStrategy.MARKET,
                                     side=side, amount=amount, price=self.processed_data["reference_price"],
                                     level_id="position_rebalance")
        return CreateExecutorAction(controller_id=self.config.id, executor_config=config)
