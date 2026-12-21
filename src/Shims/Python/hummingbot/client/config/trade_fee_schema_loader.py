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
"""TradeFeeSchemaLoader: a connector's fee schema with the user's fee overrides laid over it."""
from decimal import Decimal

from hummingbot.client.config.fee_overrides_config_map import fee_overrides_config_map
from hummingbot.client.settings import AllConnectorSettings
from hummingbot.core.data_type.trade_fee import TokenAmount, TradeFeeSchema


class TradeFeeSchemaLoader:
    @classmethod
    def configured_schema_for_exchange(cls, exchange_name: str) -> TradeFeeSchema:
        settings = AllConnectorSettings.get_connector_settings()
        if exchange_name not in settings:
            raise Exception(f"Invalid connector. {exchange_name} does not exist in AllConnectorSettings")
        return cls._superimpose_overrides(exchange_name, settings[exchange_name].trade_fee_schema)

    @staticmethod
    def _value(key: str):
        var = fee_overrides_config_map.get(key)
        return var.value if var else None

    @classmethod
    def _superimpose_overrides(cls, exchange: str, schema: TradeFeeSchema):
        """an override with a value replaces the schema's (percent values are given in percent); the schema object
        itself is changed, as hummingbot does"""
        schema.percent_fee_token = cls._value(f"{exchange}_percent_fee_token") or schema.percent_fee_token
        maker = cls._value(f"{exchange}_maker_percent_fee")
        if maker is not None:
            schema.maker_percent_fee_decimal = maker / Decimal("100")
        taker = cls._value(f"{exchange}_taker_percent_fee")
        if taker is not None:
            schema.taker_percent_fee_decimal = taker / Decimal("100")
        deducted = cls._value(f"{exchange}_buy_percent_fee_deducted_from_returns")
        if deducted is not None:
            schema.buy_percent_fee_deducted_from_returns = deducted
        schema.maker_fixed_fees = cls._value(f"{exchange}_maker_fixed_fees") or schema.maker_fixed_fees
        schema.maker_fixed_fees = [TokenAmount(*fee) for fee in schema.maker_fixed_fees]
        schema.taker_fixed_fees = cls._value(f"{exchange}_taker_fixed_fees") or schema.taker_fixed_fees
        schema.taker_fixed_fees = [TokenAmount(*fee) for fee in schema.taker_fixed_fees]
        schema.validate_schema()
        return schema
