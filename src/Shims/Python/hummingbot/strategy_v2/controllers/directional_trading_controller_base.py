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
"""Directional controller: a signal (+1 / -1) opens a PositionExecutor with the triple barrier of the config, at most
max_executors_per_side per side and one per cooldown_time."""
from decimal import Decimal
from typing import List, Optional

import pandas as pd
from pydantic import Field, field_validator

from hummingbot.client.ui.interface_utils import format_df_for_printout
from hummingbot.core.data_type.common import MarketDict, OrderType, PositionMode, PriceType, TradeType
from hummingbot.strategy_v2.controllers.controller_base import ControllerBase, ControllerConfigBase
from hummingbot.strategy_v2.executors.data_types import ConnectorPair
from hummingbot.strategy_v2.executors.position_executor.data_types import (
    PositionExecutorConfig,
    TrailingStop,
    TripleBarrierConfig,
)
from hummingbot.strategy_v2.models.executor_actions import CreateExecutorAction, ExecutorAction


def _prompt(text: str, updatable: bool = False, on_new: bool = True) -> dict:
    extra = {"prompt": text}
    if on_new:
        extra["prompt_on_new"] = True
    if updatable:
        extra["is_updatable"] = True
    return extra


def parse_trailing_stop_text(v):
    """'activation,delta' -> TrailingStop; '' -> None"""
    if isinstance(v, str):
        if v == "":
            return None
        activation, delta = v.split(",")
        return TrailingStop(activation_price=Decimal(activation), trailing_delta=Decimal(delta))
    return v


def parse_decimal_text(v):
    if isinstance(v, str):
        if v == "":
            return None
        return Decimal(v)
    return v


def parse_order_type(v) -> OrderType:
    if isinstance(v, OrderType):
        return v
    if v is None:
        return OrderType.MARKET
    if isinstance(v, str):
        name = v.replace("OrderType.", "").upper()
        if name in OrderType.__members__:
            return OrderType[name]
    elif isinstance(v, int):
        try:
            return OrderType(v)
        except ValueError:
            pass
    raise ValueError(f"Invalid order type: {v}. Valid options are: {', '.join(OrderType.__members__)}")


def parse_position_mode(v):
    if isinstance(v, str):
        if v.upper() in PositionMode.__members__:
            return PositionMode[v.upper()]
        raise ValueError(f"Invalid position mode: {v}. Valid options are: {', '.join(PositionMode.__members__)}")
    return v


class DirectionalTradingControllerConfigBase(ControllerConfigBase):
    controller_type: str = "directional_trading"
    connector_name: str = Field(default="binance_perpetual", json_schema_extra=_prompt(
        "Enter the connector name (e.g., binance_perpetual): "))
    trading_pair: str = Field(default="WLD-USDT", json_schema_extra=_prompt(
        "Enter the trading pair to trade on (e.g., WLD-USDT): "))
    max_executors_per_side: int = Field(default=2, json_schema_extra=_prompt(
        "Enter the maximum number of executors per side (e.g., 2): ", True))
    cooldown_time: int = Field(default=60 * 5, gt=0, json_schema_extra=_prompt(
        "Enter the cooldown time in seconds after executing a signal (e.g., 300 for 5 minutes): ", True))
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

    @field_validator("trailing_stop", mode="before")
    @classmethod
    def parse_trailing_stop(cls, v):
        return parse_trailing_stop_text(v)

    @field_validator("time_limit", "stop_loss", "take_profit", mode="before")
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

    @property
    def triple_barrier_config(self) -> TripleBarrierConfig:
        # a taker controller: opens, stop loss and time limit go to market
        return TripleBarrierConfig(stop_loss=self.stop_loss, take_profit=self.take_profit,
                                   time_limit=self.time_limit, trailing_stop=self.trailing_stop,
                                   open_order_type=OrderType.MARKET,
                                   take_profit_order_type=self.take_profit_order_type,
                                   stop_loss_order_type=OrderType.MARKET, time_limit_order_type=OrderType.MARKET)

    def update_markets(self, markets: MarketDict) -> MarketDict:
        return markets.add_or_update(self.connector_name, self.trading_pair)


class DirectionalTradingControllerBase(ControllerBase):
    def __init__(self, config: DirectionalTradingControllerConfigBase, *args, **kwargs):
        super().__init__(config, *args, **kwargs)
        self.config = config
        self.market_data_provider.initialize_rate_sources([ConnectorPair(
            connector_name=config.connector_name, trading_pair=config.trading_pair)])

    def determine_executor_actions(self) -> List[ExecutorAction]:
        actions = []
        actions.extend(self.create_actions_proposal())
        actions.extend(self.stop_actions_proposal())
        return actions

    async def update_processed_data(self):
        # a controller of the versions before 2.0 answers get_signal() and leaves the rest to its base
        signal = self.get_signal() if hasattr(self, "get_signal") else 0
        self.processed_data = {"signal": signal, "features": pd.DataFrame()}

    def create_actions_proposal(self) -> List[ExecutorAction]:
        actions = []
        signal = self.processed_data["signal"]
        if signal != 0 and self.can_create_executor(signal):
            price = self.market_data_provider.get_price_by_type(self.config.connector_name, self.config.trading_pair,
                                                                PriceType.MidPrice)
            amount = self.config.total_amount_quote / price / Decimal(self.config.max_executors_per_side)
            side = TradeType.BUY if signal > 0 else TradeType.SELL
            actions.append(CreateExecutorAction(controller_id=self.config.id,
                                                executor_config=self.get_executor_config(side, price, amount)))
        return actions

    def can_create_executor(self, signal: int) -> bool:
        same_side = self.filter_executors(
            executors=self.executors_info,
            filter_func=lambda x: x.is_active and (x.side == TradeType.BUY if signal > 0 else TradeType.SELL))
        last = max([e.timestamp for e in same_side], default=0)
        return (len(same_side) < self.config.max_executors_per_side
                and self.market_data_provider.time() - last > self.config.cooldown_time)

    def stop_actions_proposal(self) -> List[ExecutorAction]:
        return []

    def get_executor_config(self, trade_type: TradeType, price: Decimal, amount: Decimal):
        return PositionExecutorConfig(timestamp=self.market_data_provider.time(),
                                      connector_name=self.config.connector_name,
                                      trading_pair=self.config.trading_pair, side=trade_type, entry_price=price,
                                      amount=amount, triple_barrier_config=self.config.triple_barrier_config,
                                      leverage=self.config.leverage)

    def to_format_status(self) -> List[str]:
        df = self.processed_data.get("features", pd.DataFrame())
        if df.empty:
            return []
        return [format_df_for_printout(df.tail(5), table_format="psql")]
