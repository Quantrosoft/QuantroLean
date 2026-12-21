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
"""Config bases of hummingbot's classic (non-script) strategies: strategy name, exchange and market, or a maker and
a taker market; each value is checked by the client's validators."""
from pydantic import Field, field_validator
from pydantic_core.core_schema import ValidationInfo

from hummingbot.client.config.config_data_types import BaseClientModel, ClientConfigEnum
from hummingbot.client.config.config_validators import (
    validate_exchange,
    validate_market_trading_pair,
    validate_strategy,
)
from hummingbot.client.settings import AllConnectorSettings


def _raise_if(message):
    if message is not None:
        raise ValueError(message)


class BaseStrategyConfigMap(BaseClientModel):
    strategy: str = Field(default=..., json_schema_extra={
        "prompt": "Enter the strategy name (e.g., market_making, arbitrage): ", "prompt_on_new": True})

    @field_validator("strategy", mode="before")
    @classmethod
    def validate_strategy(cls, v: str):
        _raise_if(validate_strategy(v))
        return v


class BaseTradingStrategyConfigMap(BaseStrategyConfigMap):
    exchange: str = Field(default=..., description="The name of the exchange connector.", json_schema_extra={
        "prompt": "Input your maker spot connector", "prompt_on_new": True})
    market: str = Field(default=..., description="The trading pair.", json_schema_extra={
        "prompt": "Enter the token trading pair you would like to trade on (e.g. BTC-USDT)", "prompt_on_new": True})

    @field_validator("exchange", mode="before")
    @classmethod
    def validate_exchange(cls, v: str):
        _raise_if(validate_exchange(v))
        cls.model_fields["exchange"].annotation = ClientConfigEnum(
            value="Exchanges", names={e: e for e in sorted(AllConnectorSettings.get_exchange_names())}, type=str)
        cls._clear_schema_cache()
        return v

    @field_validator("market", mode="before")
    def validate_exchange_trading_pair(cls, v: str, validation_info: ValidationInfo):
        _raise_if(validate_market_trading_pair(validation_info.data.get("exchange"), v))
        return v


class BaseTradingStrategyMakerTakerConfigMap(BaseStrategyConfigMap):
    maker_market: str = Field(default=..., description="The name of the maker exchange connector.",
                              json_schema_extra={"prompt": "Enter your maker spot connector", "prompt_on_new": True})
    taker_market: str = Field(default=..., description="The name of the taker exchange connector.",
                              json_schema_extra={"prompt": "Enter your taker spot connector", "prompt_on_new": True})
    maker_market_trading_pair: str = Field(default=..., description="The name of the maker trading pair.",
                                           json_schema_extra={
                                               "prompt": "Enter the token trading pair you would like to trade on "
                                                         "maker market: (e.g. BTC-USDT)", "prompt_on_new": True})
    taker_market_trading_pair: str = Field(default=..., description="The name of the taker trading pair.",
                                           json_schema_extra={
                                               "prompt": "Enter the token trading pair you would like to trade on "
                                                         "maker market: (e.g. BTC-USDT)", "prompt_on_new": True})

    @field_validator("maker_market_trading_pair", "taker_market_trading_pair", mode="before")
    def validate_exchange_trading_pair(cls, v: str, validation_info: ValidationInfo):
        market_field = "maker_market" if validation_info.field_name == "maker_market_trading_pair" else "taker_market"
        _raise_if(validate_market_trading_pair(validation_info.data.get(market_field), v))
        return v
